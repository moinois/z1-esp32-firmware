"""Read-only communication checks for a physically attached motion controller."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import math
import os
import re
import threading
import time
from typing import Any, Callable

import pytest

from tests.hardware.hil_config import expected_firmware_version_text
from tests.hardware.hil_protocol import (
    GENERAL_COMMAND,
    SINGLE_COMMAND,
    ProtocolClient,
    ReceivedFrame,
    TcpProtocolClient,
)


EvidenceRecorder = Callable[[dict[str, Any]], None]
_CONTROLLER_VERSION = re.compile(rb"[0-9]+\.[0-9]+\.[0-9]+c?")
_STATUS_TRAILER = re.compile(
    rb"\|E:[01],[01],[01],[0-9]+,[0-9]+\|OTA:[0-9]+,[0-9]+>\n\Z"
)
_COORDINATE_FIELDS = (b"MPos", b"WPos")
_CONTROLLER_RX_ALARM = (
    b"ALARM: Mainboard did not receive a status response from the CTRL"
)
def _require_physical_controller() -> None:
    """Skips unless the operator declares the installed controller board."""

    if os.getenv("Z1_HIL_CONTROLLER") != "1":
        pytest.skip("physical controller not declared with Z1_HIL_CONTROLLER=1")


def _payload_for(frames: list[ReceivedFrame], frame_type: int) -> bytes:
    """Returns the first required controller response payload."""

    frame = next((item for item in frames if item.frame_type == frame_type), None)
    assert frame is not None, [(hex(item.frame_type), item.payload) for item in frames]
    return frame.payload


def _record_observation(
    record: EvidenceRecorder,
    *,
    operation: str,
    request_type: int,
    request_payload: bytes,
    elapsed_seconds: float,
    frames: list[ReceivedFrame],
) -> None:
    """Adds one lossless ASCII controller exchange to the HIL report."""

    record(
        {
            "operation": operation,
            "request": {
                "frame_type": f"0x{request_type:02x}",
                "payload_ascii": request_payload.decode(
                    "ascii", errors="backslashreplace"
                ),
            },
            "elapsed_ms": round(elapsed_seconds * 1000.0, 3),
            "responses": [
                {
                    "frame_type": f"0x{frame.frame_type:02x}",
                    "payload_hex": frame.payload.hex(),
                    "payload_ascii": frame.payload.decode(
                        "ascii", errors="backslashreplace"
                    ),
                }
                for frame in frames
            ],
        }
    )


def _assert_no_controller_rx_alarm(frames: list[ReceivedFrame]) -> None:
    """Rejects the routed inactivity alarm during an otherwise safe read."""

    assert not any(
        _CONTROLLER_RX_ALARM in frame.payload for frame in frames
    ), [(hex(frame.frame_type), frame.payload) for frame in frames]


def _exchange_read(
    protocol_client: ProtocolClient,
    request_type: int,
    request_payload: bytes,
    record: EvidenceRecorder,
    operation: str,
) -> list[ReceivedFrame]:
    """Runs and records one bounded transport-neutral read operation."""

    started = time.monotonic()
    frames = protocol_client.exchange(request_type, request_payload, 5.0)
    _assert_no_controller_rx_alarm(frames)
    _record_observation(
        record,
        operation=operation,
        request_type=request_type,
        request_payload=request_payload,
        elapsed_seconds=time.monotonic() - started,
        frames=frames,
    )
    return frames


def _persistent_tcp_read(
    protocol_client: TcpProtocolClient,
    request_type: int,
    request_payload: bytes,
    response_type: int,
    record: EvidenceRecorder,
    operation: str,
) -> list[ReceivedFrame]:
    """Runs one read while retaining the TCP slot for the next operation."""

    started = time.monotonic()
    protocol_client.send(request_type, request_payload)
    frames = protocol_client.receive(
        5.0, terminal_types=frozenset({response_type})
    )
    _assert_no_controller_rx_alarm(frames)
    _record_observation(
        record,
        operation=operation,
        request_type=request_type,
        request_payload=request_payload,
        elapsed_seconds=time.monotonic() - started,
        frames=frames,
    )
    return frames


def _assert_version_payload(version: bytes) -> str:
    """Validates and returns the controller portion of the combined identity."""

    prefix = b"version = "
    suffix = b"." + expected_firmware_version_text().encode("ascii") + b"\n"
    assert version.startswith(prefix), version
    assert version.endswith(suffix), version
    controller = version[len(prefix) : -len(suffix)]
    assert _CONTROLLER_VERSION.fullmatch(controller), version
    expected_controller = os.getenv("Z1_HIL_CONTROLLER_VERSION")
    if expected_controller:
        assert controller.decode("ascii") == expected_controller
    return controller.decode("ascii")


def _assert_idle_status(status: bytes) -> None:
    """Validates the safe state and mandatory aggregate status structure."""

    assert _status_state(status) == b"Idle", status


def _status_state(status: bytes) -> bytes:
    """Validates the aggregate structure and returns its controller state."""

    assert status.startswith(b"<"), status
    state, separator, _ = status[1:].partition(b"|")
    assert separator and state, status
    assert _STATUS_TRAILER.search(status), status
    for field in _COORDINATE_FIELDS:
        match = re.search(rb"\|" + field + rb":([^|>]+)", status)
        assert match is not None, status
        values = match.group(1).split(b",")
        assert len(values) == 5, (field, values)
        assert all(math.isfinite(float(value)) for value in values)
    return state


def _assert_diagnostic_payload(diagnostic: bytes) -> None:
    """Validates a live controller diagnostic augmented by the ESP."""

    assert diagnostic.startswith(b"{"), diagnostic
    assert diagnostic.endswith(b"}\n"), diagnostic
    assert b"|C:1|" in diagnostic, diagnostic
    assert re.search(rb"\|RSSI:-?[0-9]+}\n\Z", diagnostic), diagnostic


def _version_payload(
    protocol_client: ProtocolClient,
    record: EvidenceRecorder,
    operation_prefix: str,
) -> bytes:
    """Ignores retained output until the normative text response arrives."""

    prefix = b"version = "
    suffix = b"." + expected_firmware_version_text().encode("ascii") + b"\n"
    observed: list[ReceivedFrame] = []
    deadline = time.monotonic() + 30.0
    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        observed.extend(
            _exchange_read(
                protocol_client,
                GENERAL_COMMAND,
                b"version",
                record,
                f"{operation_prefix}-attempt-{attempt}",
            )
        )
        version = next(
            (
                item.payload
                for item in observed
                if item.frame_type == 0x83
                and item.payload.startswith(prefix)
                and item.payload.endswith(suffix)
                and 0 < len(item.payload) - len(prefix) - len(suffix) < 64
            ),
            None,
        )
        if version is not None:
            return version
        time.sleep(0.25)
    pytest.fail(
        "no controller version response: "
        + repr([(hex(item.frame_type), item.payload) for item in observed])
    )


def _stable_idle_status(
    protocol_client: ProtocolClient,
    record: EvidenceRecorder,
    operation_prefix: str,
) -> bytes:
    """Requires three consecutive safe idle samples after controller startup."""

    deadline = time.monotonic() + 30.0
    attempt = 0
    consecutive_idle = 0
    latest = b""
    while time.monotonic() < deadline:
        attempt += 1
        frames = _exchange_read(
            protocol_client,
            SINGLE_COMMAND,
            b"?",
            record,
            f"{operation_prefix}-attempt-{attempt}",
        )
        latest = _payload_for(frames, 0x81)
        state = _status_state(latest)
        consecutive_idle = consecutive_idle + 1 if state == b"Idle" else 0
        if consecutive_idle == 3:
            return latest
        time.sleep(0.4)
    pytest.fail(
        "controller did not expose three consecutive Idle samples during "
        f"read-only preflight: {latest!r}"
    )


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.controller
@pytest.mark.requirement("LPC-001")
@pytest.mark.requirement("STAT-005")
@pytest.mark.requirement("STAT-007")
@pytest.mark.requirement("STAT-009")
@pytest.mark.requirement("UART-003")
def test_physical_controller_reports_version_status_and_diagnostics(
    protocol_client,
    hil_evidence,
) -> None:
    """Proves bidirectional UART composition without issuing motion commands."""

    _require_physical_controller()
    version = _version_payload(protocol_client, hil_evidence, "identity")
    _assert_version_payload(version)

    _stable_idle_status(protocol_client, hil_evidence, "safe-status")

    diagnostic = _payload_for(
        _exchange_read(
            protocol_client,
            GENERAL_COMMAND,
            b"diagnose",
            hil_evidence,
            "diagnostic",
        ),
        0x82,
    )
    _assert_diagnostic_payload(diagnostic)


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.controller
@pytest.mark.requirement("ROUTE-018")
@pytest.mark.requirement("STAT-005")
@pytest.mark.requirement("UART-003")
def test_physical_controller_forwards_representative_read_query(
    protocol_client,
    hil_evidence,
) -> None:
    """Uses one safe LPC query to prove the ESP's transparent command path."""

    _require_physical_controller()
    _stable_idle_status(protocol_client, hil_evidence, "routing-probe-preflight")
    frames = _exchange_read(
        protocol_client,
        GENERAL_COMMAND,
        b"M114.2",
        hil_evidence,
        "representative-controller-read",
    )
    response = b"".join(frame.payload for frame in frames)
    assert re.search(rb"MCS: X:-?[0-9].*Y:-?[0-9].*Z:-?[0-9]", response), response
    status = _payload_for(
        _exchange_read(
            protocol_client,
            SINGLE_COMMAND,
            b"?",
            hil_evidence,
            "post-representative-controller-read",
        ),
        0x81,
    )
    _assert_idle_status(status)


@pytest.mark.hardware
@pytest.mark.motion
@pytest.mark.controller
@pytest.mark.tcp
@pytest.mark.requirement("LPC-001")
@pytest.mark.requirement("ROUTE-002")
@pytest.mark.requirement("STAT-001")
@pytest.mark.requirement("STAT-003")
@pytest.mark.requirement("STAT-004")
@pytest.mark.requirement("STAT-005")
@pytest.mark.requirement("UART-003")
def test_physical_controller_homing_exposes_home_then_idle_status(
    tcp_host: str,
    hil_evidence,
) -> None:
    """Issues direct G28.2 only from Idle and observes the homing lifecycle."""

    _require_physical_controller()
    command_client = TcpProtocolClient(tcp_host)
    status_client = TcpProtocolClient(tcp_host)
    try:
        _stable_idle_status(status_client, hil_evidence, "homing-preflight")
        started = time.monotonic()
        command_client.send(GENERAL_COMMAND, b"G28.2")
        saw_home = False
        consecutive_idle = 0
        deadline = started + 120.0
        sample = 0
        while time.monotonic() < deadline:
            sample += 1
            frames = _exchange_read(
                status_client,
                SINGLE_COMMAND,
                b"?",
                hil_evidence,
                f"homing-status-{sample}",
            )
            state = _status_state(_payload_for(frames, 0x81))
            assert state != b"Alarm", "controller entered Alarm during homing"
            if state == b"Home":
                saw_home = True
                consecutive_idle = 0
            elif state == b"Idle" and saw_home:
                consecutive_idle += 1
                if consecutive_idle == 3:
                    break
            else:
                consecutive_idle = 0
            time.sleep(0.1)
        assert saw_home, "no Home status was observed after G28.2"
        assert consecutive_idle == 3, "controller did not return to stable Idle"

        completion_started = time.monotonic()
        completion = command_client.receive(10.0)
        _assert_no_controller_rx_alarm(completion)
        _record_observation(
            hil_evidence,
            operation="homing-command-completion",
            request_type=GENERAL_COMMAND,
            request_payload=b"G28.2",
            elapsed_seconds=time.monotonic() - completion_started,
            frames=completion,
        )
        assert not any(frame.frame_type == 0x81 for frame in completion), completion
        assert b"ok" in b"".join(frame.payload.lower() for frame in completion)
    finally:
        command_client.close()
        status_client.close()


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.controller
@pytest.mark.requirement("LPC-001")
@pytest.mark.requirement("UART-003")
@pytest.mark.requirement("UART-004")
def test_physical_controller_remains_responsive_across_alternating_reads(
    protocol_client,
    hil_evidence,
) -> None:
    """Spans the inactivity window using only status, diagnostic, and version reads."""

    _require_physical_controller()
    version = _version_payload(
        protocol_client, hil_evidence, "alternating-identity"
    )
    _assert_version_payload(version)
    _stable_idle_status(protocol_client, hil_evidence, "alternating-preflight")
    for cycle in range(12):
        status = _payload_for(
            _exchange_read(
                protocol_client,
                SINGLE_COMMAND,
                b"?",
                hil_evidence,
                f"cycle-{cycle + 1}-status",
            ),
            0x81,
        )
        _assert_idle_status(status)
        if cycle % 2 == 0:
            diagnostic = _payload_for(
                _exchange_read(
                    protocol_client,
                    GENERAL_COMMAND,
                    b"diagnose",
                    hil_evidence,
                    f"cycle-{cycle + 1}-diagnostic",
                ),
                0x82,
            )
            _assert_diagnostic_payload(diagnostic)
        else:
            version = _version_payload(
                protocol_client,
                hil_evidence,
                f"cycle-{cycle + 1}-version",
            )
            _assert_version_payload(version)
        time.sleep(0.55)


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.controller
@pytest.mark.tcp
@pytest.mark.requirement("TCP-001")
@pytest.mark.requirement("LPC-001")
@pytest.mark.requirement("UART-003")
def test_four_tcp_clients_can_read_controller_snapshots_concurrently(
    tcp_host: str,
    hil_evidence,
) -> None:
    """Keeps all four TCP slots open while each reads safe controller data."""

    _require_physical_controller()
    preflight = TcpProtocolClient(tcp_host)
    try:
        version = _version_payload(preflight, hil_evidence, "concurrent-identity")
        _assert_version_payload(version)
        _stable_idle_status(preflight, hil_evidence, "concurrent-preflight")
    finally:
        preflight.close()
    barrier = threading.Barrier(4)

    def worker(index: int) -> None:
        client = TcpProtocolClient(tcp_host)
        try:
            barrier.wait(timeout=5.0)
            status = _payload_for(
                _persistent_tcp_read(
                    client,
                    SINGLE_COMMAND,
                    b"?",
                    0x81,
                    hil_evidence,
                    f"client-{index}-status",
                ),
                0x81,
            )
            _assert_idle_status(status)
            diagnostic = _payload_for(
                _persistent_tcp_read(
                    client,
                    GENERAL_COMMAND,
                    b"diagnose",
                    0x82,
                    hil_evidence,
                    f"client-{index}-diagnostic",
                ),
                0x82,
            )
            _assert_diagnostic_payload(diagnostic)
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(worker, index) for index in range(1, 5)]
        for future in futures:
            future.result(timeout=15.0)
