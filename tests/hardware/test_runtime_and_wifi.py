"""Read-only runtime, Wi-Fi, and cross-transport target validation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import signal
import socket
import time
import urllib.request

import pytest

from tests.hardware.hil_file_transfer import (
    download_file,
    temporary_file_replacement,
)
from tests.hardware.hil_protocol import (
    GENERAL_COMMAND,
    SINGLE_COMMAND,
    TcpProtocolClient,
)


def _payloads(frames) -> bytes:
    return b"\n".join(frame.payload for frame in frames)


_CLOCK_RESPONSE = re.compile(rb"time = (-?\d+)\r\n\Z")
_SERIAL_RESPONSE = re.compile(rb"sn = (null|[\x20-\x7e]{1,32})\n\Z")
_RUNTIME_RESPONSE = re.compile(
    rb"sys-time-data = "
    rb"(null|invalid|\d{4}/\d{2}/\d{2} \d{2}:\d{2}),"
    rb"(\d+),(\d+)\n\Z"
)


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.wifi
@pytest.mark.requirement("NET-007")
def test_default_station_hostname_resolves_selected_target(
    tcp_host: str, hil_evidence
) -> None:
    """Observes the target's exact DHCP/interface hostname from the host."""

    observed_hostname = os.getenv("Z1_HIL_INTERFACE_HOSTNAME")
    if not observed_hostname:
        pytest.skip(
            "interface hostname observation requires "
            "Z1_HIL_INTERFACE_HOSTNAME=espressif"
        )
    assert observed_hostname == "espressif", (
        "NET-007 requires the exact default hostname 'espressif', got "
        f"{observed_hostname!r}"
    )
    try:
        records = socket.getaddrinfo(
            observed_hostname,
            None,
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror as error:
        pytest.fail(f"cannot observe interface hostname {observed_hostname!r}: {error}")
    addresses = sorted({record[4][0] for record in records})
    assert tcp_host in addresses, (
        f"selected target {tcp_host} is absent from {observed_hostname!r} "
        f"interface records {addresses!r}"
    )
    hil_evidence({
        "operation": "default-interface-hostname",
        "hostname": observed_hostname,
        "selected_target": tcp_host,
        "observed_ipv4": addresses,
    })


def _runtime_response(frames, pattern: re.Pattern[bytes]) -> bytes:
    """Returns one normative runtime response despite unrelated broadcasts."""

    matching = [
        frame for frame in frames if pattern.fullmatch(frame.payload)
    ]
    assert matching, [
        (hex(frame.frame_type), frame.payload) for frame in frames
    ]
    assert len(matching) == 1, [
        (hex(frame.frame_type), frame.payload) for frame in matching
    ]
    assert matching[0].frame_type == 0x90, (
        f"runtime response used {matching[0].frame_type:#04x}, expected 0x90",
        matching[0].payload,
    )
    return matching[0].payload


def _directory_snapshot(client, path: bytes) -> bytes:
    """Returns directory data without depending on protocol frame chunking."""

    return b"".join(
        frame.payload
        for frame in client.exchange(GENERAL_COMMAND, b"ls " + path, 5.0)
        if frame.frame_type == 0x83
    )


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.requirement("RUN-002")
@pytest.mark.requirement("RUN-010")
@pytest.mark.requirement("RUN-011")
@pytest.mark.requirement("RUN-012")
@pytest.mark.requirement("RUN-020")
@pytest.mark.requirement("RUN-040")
@pytest.mark.requirement("RUN-041")
@pytest.mark.requirement("RUN-042")
def test_runtime_and_serial_reads(protocol_client, hil_evidence) -> None:
    """Validates exact read replies without exposing the stored serial value."""

    serial = _runtime_response(
        protocol_client.exchange(GENERAL_COMMAND, b"sn-get", 4.0),
        _SERIAL_RESPONSE,
    )
    serial_match = _SERIAL_RESPONSE.fullmatch(serial)
    assert serial_match, serial

    clocks: list[int] = []
    runtimes: list[tuple[int, int]] = []
    timestamps: list[str] = []
    for _ in range(2):
        clock = _runtime_response(
            protocol_client.exchange(GENERAL_COMMAND, b"time", 4.0),
            _CLOCK_RESPONSE,
        )
        clock_match = _CLOCK_RESPONSE.fullmatch(clock)
        assert clock_match, clock
        clocks.append(int(clock_match.group(1)))

        runtime = _runtime_response(
            protocol_client.exchange(GENERAL_COMMAND, b"sys-time", 4.0),
            _RUNTIME_RESPONSE,
        )
        runtime_match = _RUNTIME_RESPONSE.fullmatch(runtime)
        assert runtime_match, runtime
        timestamps.append(runtime_match.group(1).decode("ascii"))
        runtimes.append((int(runtime_match.group(2)), int(runtime_match.group(3))))

    assert clocks[1] >= clocks[0]
    assert runtimes[1][0] >= runtimes[0][0]
    assert runtimes[1][1] >= runtimes[0][1]
    hil_evidence({
        "operation": "runtime-read-shape-and-repeatability",
        "serial_state": "missing" if serial_match.group(1) == b"null" else "present",
        "clock_delta_seconds": clocks[1] - clocks[0],
        "runtime_counter_deltas": [
            runtimes[1][0] - runtimes[0][0],
            runtimes[1][1] - runtimes[0][1],
        ],
        "first_boot_states": timestamps,
    })


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.sd
@pytest.mark.requirement("RUN-021")
@pytest.mark.requirement("RUN-022")
@pytest.mark.requirement("RUN-023")
def test_wall_clock_set_is_silent_and_logs_exact_marker(
    protocol_client, sd_fixture, hil_evidence
) -> None:
    """Sets the target to current host time and observes its required effects."""

    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    runtime_before = _runtime_response(
        protocol_client.exchange(GENERAL_COMMAND, b"sys-time", 4.0),
        _RUNTIME_RESPONSE,
    )
    before_match = _RUNTIME_RESPONSE.fullmatch(runtime_before)
    assert before_match, runtime_before
    requested = int(time.time())
    marker = f"Time set successfully: {requested} (".encode("ascii")

    with temporary_file_replacement(
        protocol_client, "/sd/serial.log", b"\n"
    ):
        set_frames = protocol_client.exchange(
            GENERAL_COMMAND,
            f"time {requested}".encode("ascii"),
            1.0,
        )
        assert not any(frame.frame_type == 0x90 for frame in set_frames), [
            (hex(frame.frame_type), frame.payload) for frame in set_frames
        ]

        clock = _runtime_response(
            protocol_client.exchange(GENERAL_COMMAND, b"time", 4.0),
            _CLOCK_RESPONSE,
        )
        clock_match = _CLOCK_RESPONSE.fullmatch(clock)
        assert clock_match, clock
        observed = int(clock_match.group(1))
        assert requested <= observed <= requested + 5

        deadline = time.monotonic() + 8.0
        records = b""
        while time.monotonic() < deadline:
            time.sleep(0.25)
            records = download_file(
                protocol_client, "/sd/serial.log", verify_md5=False
            )
            if marker in records:
                break
        assert b"APP_FILE" in records
        assert marker in records

    runtime_after = _runtime_response(
        protocol_client.exchange(GENERAL_COMMAND, b"sys-time", 4.0),
        _RUNTIME_RESPONSE,
    )
    after_match = _RUNTIME_RESPONSE.fullmatch(runtime_after)
    assert after_match, runtime_after
    first_boot_before = before_match.group(1)
    first_boot_after = after_match.group(1)
    first_boot_deadline = time.monotonic() + 5.0
    while (
        first_boot_before == b"null"
        and first_boot_after == b"null"
        and time.monotonic() < first_boot_deadline
    ):
        time.sleep(0.1)
        runtime_after = _runtime_response(
            protocol_client.exchange(GENERAL_COMMAND, b"sys-time", 4.0),
            _RUNTIME_RESPONSE,
        )
        after_match = _RUNTIME_RESPONSE.fullmatch(runtime_after)
        assert after_match, runtime_after
        first_boot_after = after_match.group(1)
    if first_boot_before != b"null":
        assert first_boot_after == first_boot_before
    else:
        assert first_boot_after not in {b"null", b"invalid"}

    hil_evidence({
        "operation": "wall-clock-set-and-diagnostic",
        "requested_unix_seconds": requested,
        "observed_unix_seconds": observed,
        "first_boot_before": (
            "missing" if first_boot_before == b"null" else "present"
        ),
        "first_boot_after": (
            "missing" if first_boot_after == b"null" else "present"
        ),
        "diagnostic_tag": "APP_FILE",
    })


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.sd
@pytest.mark.requirement("REC-001")
@pytest.mark.requirement("REC-002")
def test_recording_control_stays_inactive_and_stops_while_idle(
    protocol_client, sd_fixture
) -> None:
    """Proves an idle machine accepts M951 without creating an AVI segment."""

    status = protocol_client.exchange(SINGLE_COMMAND, b"?", 4.0)
    snapshots = [frame.payload for frame in status if frame.frame_type == 0x81]
    if not snapshots or not snapshots[-1].startswith(b"<Idle|"):
        pytest.skip("recording control requires an idle physical machine")

    videos_before = _directory_snapshot(protocol_client, b"/sd/videos")
    try:
        started = protocol_client.exchange(GENERAL_COMMAND, b"M951", 4.0)
        assert any(
            frame.frame_type == GENERAL_COMMAND and frame.payload == b"ok\n"
            for frame in started
        )
        # Observe several recording-task intervals while the physical motion
        # board remains idle. The directory must remain byte-for-byte stable.
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            current = protocol_client.exchange(SINGLE_COMMAND, b"?", 4.0)
            current_snapshots = [
                frame.payload for frame in current if frame.frame_type == 0x81
            ]
            assert current_snapshots and current_snapshots[-1].startswith(b"<Idle|")
            time.sleep(0.2)
        assert _directory_snapshot(protocol_client, b"/sd/videos") == videos_before
    finally:
        stopped = protocol_client.exchange(GENERAL_COMMAND, b"M952", 4.0)
        assert any(
            frame.frame_type == GENERAL_COMMAND and frame.payload == b"ok\n"
            for frame in stopped
        )


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.wifi
@pytest.mark.requirement("NET-030")
@pytest.mark.requirement("NET-031")
@pytest.mark.requirement("NET-042")
@pytest.mark.requirement("NET-043")
def test_wifi_scan_returns_bounded_response(
    protocol_client, tcp_host: str, hil_evidence
) -> None:
    def abort_if_stuck(_signum, _frame):
        raise TimeoutError("WLAN scan exceeded its 30-second budget")

    previous_handler = signal.signal(signal.SIGALRM, abort_if_stuck)
    signal.setitimer(signal.ITIMER_REAL, 30.0)
    try:
        _test_wifi_scan_returns_bounded_response(
            protocol_client, tcp_host, hil_evidence
        )
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)


def _test_wifi_scan_returns_bounded_response(
    protocol_client, tcp_host: str, hil_evidence
) -> None:
    frames = protocol_client.exchange_until(
        GENERAL_COMMAND,
        b"wlan",
        frozenset({0x84, 0x85}),
        15.0,
    )
    scan_frames = [
        frame for frame in frames if frame.frame_type in {0x83, 0x84, 0x85}
    ]
    assert [frame.frame_type for frame in scan_frames] == [0x83, 0x83, 0x84], [
        (hex(frame.frame_type), frame.payload) for frame in frames
    ]

    progress, observations, terminal = scan_frames
    expected_progress = bytes.fromhex(
        "e6 ad a3 e5 9c a8 e6 89 ab e6 8f 8f 57 69 46 69 e7 bd 91 e7 bb"
    )
    assert progress.payload == expected_progress
    assert len(observations.payload) <= 512
    assert terminal.payload == b"ok\r\n"

    # A full response ends at a line boundary. Only the normative 512-byte
    # truncation is permitted to split its final line.
    if len(observations.payload) < 512:
        assert not observations.payload or observations.payload.endswith(b"\n")
    complete_lines = observations.payload.split(b"\n")
    if complete_lines and complete_lines[-1]:
        complete_lines.pop()
    elif complete_lines:
        complete_lines.pop()

    parsed_rssi: list[int] = []
    selected_count = 0
    for line in complete_lines:
        ssid, requires_password, rssi, selected = line.rsplit(b",", 3)
        assert ssid
        assert len(ssid) <= 31
        assert requires_password in {b"0", b"1"}
        assert selected in {b"0", b"1"}
        parsed_rssi.append(int(rssi.decode("ascii")))
        selected_count += selected == b"1"
    assert len(complete_lines) <= 20
    assert parsed_rssi == sorted(parsed_rssi, reverse=True)
    assert selected_count <= 1
    hil_evidence({
        "operation": "tcp-origin-wlan-scan",
        "response_types": [hex(frame.frame_type) for frame in scan_frames],
        "progress_bytes": len(progress.payload),
        "formatted_bytes": len(observations.payload),
        "complete_observations": len(complete_lines),
        "truncated_at_512_bytes": len(observations.payload) == 512,
        "terminal_payload": terminal.payload.decode("ascii"),
    })

    # A physical station scan can briefly defer new TCP handshakes even after
    # its protocol response has been queued. Prove bounded recovery here so
    # the immediately following cross-transport case does not inherit scan
    # settling time and report it as an ownership failure.
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((tcp_host, 2222), timeout=1.0):
                return
        except OSError:
            time.sleep(0.25)
    pytest.fail("TCP service did not recover within ten seconds after WLAN scan")


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.usb
@pytest.mark.tcp
@pytest.mark.requirement("OWN-001")
def test_usb_and_tcp_read_requests_can_coexist(usb_client, tcp_host: str) -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        usb_result = executor.submit(
            usb_client.exchange, GENERAL_COMMAND, b"ftype /", 4.0
        )
        tcp_result = executor.submit(
            TcpProtocolClient(tcp_host).exchange,
            GENERAL_COMMAND,
            b"ftype /",
            4.0,
        )
        assert usb_result.result()
        assert tcp_result.result()


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.http
@pytest.mark.wifi
@pytest.mark.requirement("PROJ-NET-DIAG-001")
def test_wifi_diagnostic_counters_are_monotonic(tcp_host: str) -> None:
    def read() -> dict:
        with urllib.request.urlopen(
            f"http://{tcp_host}/api/wifi/diagnostics", timeout=5.0
        ) as response:
            return json.load(response)

    first = read()
    second = read()
    for key in (
        "station_starts", "associations", "disconnections",
        "addresses_acquired", "addresses_lost",
    ):
        assert second[key] >= first[key]


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.usb
@pytest.mark.wifi
@pytest.mark.requirement("DISC-004")
@pytest.mark.requirement("NET-020")
def test_station_disconnect_event_is_observed_and_automatically_recovers(
    usb_client, tcp_host: str,
) -> None:
    """Uses native USB to survive the intentional station outage."""

    def diagnostics() -> dict:
        with urllib.request.urlopen(
            f"http://{tcp_host}/api/wifi/diagnostics", timeout=5.0
        ) as response:
            return json.load(response)

    before = diagnostics()
    reply = _payloads(
        usb_client.exchange(GENERAL_COMMAND, b"wlan -d", 5.0)
    )
    assert b"WiFi Disconnected!\n" in reply

    deadline = time.monotonic() + 30.0
    while time.monotonic() < deadline:
        try:
            after = diagnostics()
        except OSError:
            time.sleep(0.2)
            continue
        if (
            after["disconnections"] > before["disconnections"]
            and after["addresses_acquired"] > before["addresses_acquired"]
        ):
            return
        time.sleep(0.2)
    pytest.fail("station disconnect/reconnect events were not both observed")
