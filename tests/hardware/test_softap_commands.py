"""Transport-neutral HIL for saved SoftAP commands and live Wi-Fi queries."""

from __future__ import annotations

import os
from pathlib import Path
import re
import time
from typing import Callable
import uuid

import pytest

from tests.hardware.hil_config import resolve_target_ipv4
from tests.hardware.hil_file_transfer import download_file, upload_file
from tests.hardware.hil_protocol import ProtocolClient, TcpProtocolClient
from tests.hardware.hil_ota import (
    multipart_upload,
    wait_for_protocol_service_restart,
)

GENERAL_COMMAND = 0xA2
CONSOLE_MESSAGE = 0x90
CONSOLE_RESPONSE_ATTEMPTS = 3


def _console(
    client: ProtocolClient,
    command: bytes,
    response_matches: Callable[[str], bool] | None = None,
) -> str:
    """Returns a console payload after bounded idempotent command retries."""

    last_responses: list[str] = []
    last_error: OSError | RuntimeError | None = None
    for _ in range(CONSOLE_RESPONSE_ATTEMPTS):
        try:
            frames = client.exchange(GENERAL_COMMAND, command, 4.0)
        except (OSError, RuntimeError) as error:
            last_error = error
            continue
        last_responses = [
            frame.payload.decode("utf-8", errors="strict")
            for frame in frames
            if frame.frame_type == CONSOLE_MESSAGE
        ]
        matches = (
            last_responses
            if response_matches is None
            else [
                response
                for response in last_responses
                if response_matches(response)
            ]
        )
        if matches:
            return matches[-1]
    pytest.fail(
        f"no matching console response for {command!r} after "
        f"{CONSOLE_RESPONSE_ATTEMPTS} attempts: responses={last_responses!r}, "
        f"transport_error={last_error!r}"
    )


def _exact_console(client: ProtocolClient, command: bytes, expected: str) -> str:
    """Returns one exact command response while ignoring asynchronous alarms."""

    return _console(client, command, lambda response: response == expected)


def _settings(client: ProtocolClient) -> tuple[bool, str, str, int]:
    """Parses the normative `ap get` response without hiding delimiters."""

    frames = client.exchange(GENERAL_COMMAND, b"ap get", 4.0)
    responses = [
        frame.payload.decode("utf-8", errors="strict")
        for frame in frames
        if frame.frame_type == CONSOLE_MESSAGE
    ]
    matches = [
        re.fullmatch(
            r"AP enable=([01]) ssid=(.*?) password=(.*?) channel=(\d+)\r\n",
            response,
        )
        for response in responses
    ]
    match = next((candidate for candidate in reversed(matches) if candidate), None)
    assert match is not None, responses
    return match[1] == "1", match[2], match[3], int(match[4])


def _wait_for_settings(
    client: ProtocolClient,
    expected: tuple[bool, str, str, int],
    timeout_seconds: float = 10.0,
) -> None:
    """Ignores reboot broadcasts until the AP command service is responsive."""

    deadline = time.monotonic() + timeout_seconds
    last: object = None
    while time.monotonic() < deadline:
        try:
            last = _settings(client)
            if last == expected:
                return
        except (AssertionError, OSError) as error:
            last = error
        time.sleep(0.2)
    pytest.fail(f"saved SoftAP settings did not settle to {expected!r}: {last!r}")


def _observer_scan(host: str) -> dict[bytes, bool]:
    """Returns SSID-to-authentication observations from a separate ESP32."""

    client = TcpProtocolClient(host)
    try:
        frames = client.exchange_until(
            GENERAL_COMMAND,
            b"wlan",
            frozenset({0x84, 0x85}),
            20.0,
        )
    finally:
        client.close()
    relevant = [
        frame for frame in frames if frame.frame_type in {0x83, 0x84, 0x85}
    ]
    assert len(relevant) == 3, [
        (hex(frame.frame_type), frame.payload) for frame in frames
    ]
    progress, observations, terminal = relevant
    assert progress.frame_type == 0x83
    assert terminal.frame_type == 0x84 and terminal.payload == b"ok\r\n"
    found: dict[bytes, bool] = {}
    for line in observations.payload.splitlines():
        ssid, requires_password, _rssi, _selected = line.rsplit(b",", 3)
        found[ssid] = requires_password == b"1"
    return found


def _wait_for_observer_state(
    host: str,
    ssid: str,
    expected_password: bool | None,
    timeout_seconds: float = 30.0,
) -> dict[bytes, bool]:
    """Polls independent scans until one SSID is visible as requested or absent."""

    deadline = time.monotonic() + timeout_seconds
    encoded_ssid = ssid.encode("utf-8")
    last: dict[bytes, bool] = {}
    while time.monotonic() < deadline:
        last = _observer_scan(host)
        if expected_password is None:
            if encoded_ssid not in last:
                return last
        elif last.get(encoded_ssid) is expected_password:
            return last
        time.sleep(0.5)
    expected = "absent" if expected_password is None else (
        "WPA2" if expected_password else "open"
    )
    pytest.fail(
        f"observer did not see SoftAP {ssid!r} as {expected}; "
        f"last scan contained {len(last)} SSID(s)"
    )


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.requirement("APCMD-002")
def test_softap_get_has_the_exact_normative_shape(
    protocol_client: ProtocolClient,
) -> None:
    """Checks retained AP state over the selected framed command path."""

    enabled, name, password, channel = _settings(protocol_client)
    assert isinstance(enabled, bool)
    assert 1 <= len(name.encode("utf-8")) <= 31
    assert password == "null" or 8 <= len(password.encode("utf-8")) <= 63
    assert 1 <= channel <= 11


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.requirement("APQ-001")
@pytest.mark.requirement("APQ-002")
@pytest.mark.requirement("APQ-003")
def test_all_station_and_softap_query_parameters_reply_over_transport(
    protocol_client: ProtocolClient,
) -> None:
    """Exercises every live M482/M483 value through production adapters."""

    for prefix in ("M482", "M483"):
        for parameter in range(8):
            expected_prefix = f"{prefix} param[{parameter}]:"
            response = _console(
                protocol_client,
                f"{prefix}.{parameter}".encode("ascii"),
                lambda candidate, prefix=expected_prefix: candidate.startswith(prefix),
            )
            assert response.startswith(expected_prefix)
            assert response.endswith("\n")


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.requirement("APCFG-005")
@pytest.mark.requirement("APCMD-004")
@pytest.mark.requirement("APCMD-005")
@pytest.mark.requirement("APCMD-006")
def test_reversible_softap_mutations_update_get_and_restore(
    protocol_client: ProtocolClient,
) -> None:
    """Mutates only settings whose exact prior value can be restored."""

    enabled, name, password, _ = _settings(protocol_client)
    temporary_name = "Z1_HIL_AP"
    temporary_password = "HilPass88"
    has_sd_storage = (
        os.getenv("Z1_HIL_SD") == "1" or os.getenv("Z1_HIL_MOCK_SD") == "1"
    )
    try:
        if has_sd_storage:
            assert _exact_console(
                protocol_client,
                b"ap ssid " + temporary_name.encode(),
                "AP ssid saved, apply on reboot\r\n",
            ) == "AP ssid saved, apply on reboot\r\n"
            assert _settings(protocol_client)[1] == temporary_name
        else:
            assert _exact_console(
                protocol_client,
                b"ap ssid " + temporary_name.encode(),
                "Failed to save AP ssid\r\n",
            ) == "Failed to save AP ssid\r\n"
            assert _settings(protocol_client)[1] == temporary_name

        assert _exact_console(
            protocol_client,
            b"ap password " + temporary_password.encode(),
            "AP password saved, apply on reboot\r\n",
        ) == "AP password saved, apply on reboot\r\n"
        assert _settings(protocol_client)[2] == temporary_password

        toggle = b"ap disable" if enabled else b"ap enable"
        expected = "AP disabled\r\n" if enabled else "AP enabled\r\n"
        assert _exact_console(protocol_client, toggle, expected) == expected
        assert _settings(protocol_client)[0] is not enabled
    finally:
        ssid_restore_response = (
            "AP ssid saved, apply on reboot\r\n"
            if has_sd_storage
            else "Failed to save AP ssid\r\n"
        )
        _exact_console(
            protocol_client,
            b"ap ssid " + name.encode(),
            ssid_restore_response,
        )
        if password == "null":
            _exact_console(
                protocol_client,
                b"ap password clear",
                "AP password cleared, open network on reboot\r\n",
            )
        else:
            _exact_console(
                protocol_client,
                b"ap password " + password.encode(),
                "AP password saved, apply on reboot\r\n",
            )
        restore_toggle = b"ap enable" if enabled else b"ap disable"
        restore_response = "AP enabled\r\n" if enabled else "AP disabled\r\n"
        _exact_console(protocol_client, restore_toggle, restore_response)
        assert _settings(protocol_client)[:3] == (enabled, name, password)


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.sd
@pytest.mark.wifi
@pytest.mark.requirement("APCFG-003")
@pytest.mark.requirement("APCFG-004")
@pytest.mark.requirement("APCMD-004")
@pytest.mark.requirement("APCMD-005")
@pytest.mark.requirement("APCMD-006")
def test_external_observer_sees_softap_mode_and_authentication_changes(
    protocol_client: ProtocolClient,
    tcp_host: str,
    sd_fixture,
    hil_evidence,
) -> None:
    """Uses another ESP32 to observe AP visibility and authentication changes."""

    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    if os.getenv("Z1_HIL_AP") != "1":
        pytest.skip("declare the selected target SoftAP with Z1_HIL_AP=1")
    configured_observer = os.getenv("Z1_HIL_WIFI_OBSERVER_HOST")
    if not configured_observer:
        pytest.skip(
            "external SoftAP evidence requires Z1_HIL_WIFI_OBSERVER_HOST"
        )
    observer_host = resolve_target_ipv4(configured_observer)
    selected_target = resolve_target_ipv4(tcp_host)
    assert observer_host != selected_target, (
        "SoftAP observer must be a different device from the selected target"
    )

    original = _settings(protocol_client)
    original_config = download_file(
        protocol_client, "/sd/config.txt", verify_md5=False
    )
    temporary_name = f"Z1HIL{uuid.uuid4().hex[:8].upper()}"
    temporary_password = "HilObserve88"
    try:
        _exact_console(
            protocol_client,
            b"ap ssid " + temporary_name.encode("ascii"),
            "AP ssid saved, apply on reboot\r\n",
        )
        _exact_console(
            protocol_client,
            b"ap password " + temporary_password.encode("ascii"),
            "AP password saved, apply on reboot\r\n",
        )
        _exact_console(
            protocol_client, b"ap enable", "AP enabled\r\n"
        )
        _wait_for_observer_state(observer_host, temporary_name, True)

        _exact_console(
            protocol_client, b"ap disable", "AP disabled\r\n"
        )
        _wait_for_observer_state(observer_host, temporary_name, None)

        _exact_console(
            protocol_client,
            b"ap password clear",
            "AP password cleared, open network on reboot\r\n",
        )
        _exact_console(
            protocol_client, b"ap enable", "AP enabled\r\n"
        )
        _wait_for_observer_state(observer_host, temporary_name, False)
        hil_evidence({
            "operation": "external-softap-mode-and-authentication",
            "observer_host": observer_host,
            "selected_target": selected_target,
            "temporary_ssid": temporary_name,
            "observed_states": ["wpa2", "absent", "open"],
        })
    finally:
        enabled, name, password, _channel = original
        _exact_console(
            protocol_client,
            b"ap ssid " + name.encode("utf-8"),
            "AP ssid saved, apply on reboot\r\n",
        )
        if password == "null":
            _exact_console(
                protocol_client,
                b"ap password clear",
                "AP password cleared, open network on reboot\r\n",
            )
        else:
            _exact_console(
                protocol_client,
                b"ap password " + password.encode("utf-8"),
                "AP password saved, apply on reboot\r\n",
            )
        upload_file(protocol_client, "/sd/config.txt", original_config)
        _exact_console(
            protocol_client,
            b"ap enable" if enabled else b"ap disable",
            "AP enabled\r\n" if enabled else "AP disabled\r\n",
        )
        assert _settings(protocol_client) == original
        assert download_file(
            protocol_client, "/sd/config.txt", verify_md5=False
        ) == original_config


@pytest.mark.hardware
@pytest.mark.destructive
@pytest.mark.requirement("APCFG-001")
@pytest.mark.requirement("APCFG-002")
@pytest.mark.requirement("APCFG-003")
@pytest.mark.requirement("APCFG-004")
def test_saved_softap_settings_are_loaded_across_reboot_and_restored(
    protocol_client: ProtocolClient, tcp_host: str
) -> None:
    """Reboots through OTA twice and restores every persistent AP setting."""

    image_name = os.getenv("Z1_HIL_OTA_IMAGE")
    if not image_name:
        pytest.skip("set Z1_HIL_OTA_IMAGE to the current application image")
    image = Path(image_name)
    if not image.is_file():
        pytest.skip(f"OTA image fixture does not exist: {image}")

    original = _settings(protocol_client)
    temporary = (
        not original[0],
        original[1],
        "HilBoot88" if original[2] != "HilBoot88" else "HilBoot99",
        1 if original[3] != 1 else 2,
    )

    current = protocol_client
    try:
        _exact_console(
            current,
            f"ap channel {temporary[3]}".encode(),
            "AP channel saved, apply on reboot\r\n",
        )
        _exact_console(
            current,
            b"ap password " + temporary[2].encode(),
            "AP password saved, apply on reboot\r\n",
        )
        _exact_console(
            current,
            b"ap enable" if temporary[0] else b"ap disable",
            "AP enabled\r\n" if temporary[0] else "AP disabled\r\n",
        )

        status, _ = multipart_upload(
            tcp_host, "/update", image.read_bytes(), image.name,
            maximum_attempts=1,
        )
        assert status == 200
        current = wait_for_protocol_service_restart(
            current, tcp_host, timeout_seconds=60
        )
        _wait_for_settings(current, temporary)
    finally:
        _exact_console(
            current,
            f"ap channel {original[3]}".encode(),
            "AP channel saved, apply on reboot\r\n",
        )
        if original[2] == "null":
            _exact_console(
                current,
                b"ap password clear",
                "AP password cleared, open network on reboot\r\n",
            )
        else:
            _exact_console(
                current,
                b"ap password " + original[2].encode(),
                "AP password saved, apply on reboot\r\n",
            )
        _exact_console(
            current,
            b"ap enable" if original[0] else b"ap disable",
            "AP enabled\r\n" if original[0] else "AP disabled\r\n",
        )

        status, _ = multipart_upload(
            tcp_host, "/update", image.read_bytes(), image.name,
            maximum_attempts=1,
        )
        assert status == 200
        current = wait_for_protocol_service_restart(
            current, tcp_host, timeout_seconds=60
        )
        _wait_for_settings(current, original)
        current.close()
