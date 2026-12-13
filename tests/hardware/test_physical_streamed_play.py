"""Movement-free streamed-play integration checks on a physical Makera Z1."""

from __future__ import annotations

import hashlib
import os
import re
import time
import uuid

import pytest

from tests.hardware.hil_file_transfer import temporary_file_replacement
from tests.hardware.hil_protocol import (
    GENERAL_COMMAND,
    SINGLE_COMMAND,
    ReceivedFrame,
    TcpProtocolClient,
)


PLAY_STATUS = 0xB7
MACHINE_STATUS = 0x81
_STATUS_COORDINATE = re.compile(rb"\|(MPos|WPos):([^|>]+)")
_CONTROLLER_RX_ALARM = (
    b"ALARM: Mainboard did not receive a status response from the CTRL"
)
_PLAY_TIMEOUT_SECONDS = 90.0
_PLAY_STATUS_INTERVAL_SECONDS = 0.25


def _require_physical_playback() -> None:
    """Requires the installed controller and SD card to be declared."""

    if os.getenv("Z1_HIL_CONTROLLER") != "1":
        pytest.skip("physical controller not declared with Z1_HIL_CONTROLLER=1")
    if os.getenv("Z1_HIL_SD") != "1":
        pytest.skip("physical SD not declared with Z1_HIL_SD=1")


def _payload_for(frames: list[ReceivedFrame], frame_type: int) -> bytes:
    """Returns one required response payload."""

    frame = next((item for item in frames if item.frame_type == frame_type), None)
    assert frame is not None, [(hex(item.frame_type), item.payload) for item in frames]
    return frame.payload


def _coordinates(status: bytes) -> dict[bytes, tuple[float, ...]]:
    """Extracts both five-axis coordinate vectors from an aggregate status."""

    vectors = {
        name: tuple(float(value) for value in values.split(b","))
        for name, values in _STATUS_COORDINATE.findall(status)
    }
    assert set(vectors) == {b"MPos", b"WPos"}, status
    assert all(len(vector) == 5 for vector in vectors.values()), vectors
    return vectors


def _idle_status(client: TcpProtocolClient) -> bytes:
    """Requires stable Idle before admitting the movement-free play fixture."""

    consecutive_idle = 0
    latest = b""
    deadline = time.monotonic() + 30.0
    while time.monotonic() < deadline:
        latest = _payload_for(client.exchange(SINGLE_COMMAND, b"?", 5.0), MACHINE_STATUS)
        state = latest[1:].partition(b"|")[0] if latest.startswith(b"<") else b""
        consecutive_idle = consecutive_idle + 1 if state == b"Idle" else 0
        if consecutive_idle == 3:
            return latest
        time.sleep(0.25)
    pytest.fail(f"controller did not expose stable Idle: {latest!r}")


def _record_frames(record, operation: str, frames: list[ReceivedFrame]) -> None:
    """Stores lossless host-visible frames in the requirement report."""

    record(
        {
            "operation": operation,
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


def _play_status(client: TcpProtocolClient, record) -> bytes:
    """Returns one play-status reply while retaining all host-visible frames."""

    frames = client.exchange_until(PLAY_STATUS, b"", frozenset({PLAY_STATUS}), 2.0)
    _record_frames(record, "streamed-play-status", frames)
    assert not any(_CONTROLLER_RX_ALARM in frame.payload for frame in frames), frames
    return _payload_for(frames, PLAY_STATUS)


def _abort_active_play(
    control: TcpProtocolClient,
    status: TcpProtocolClient,
    record,
) -> None:
    """Stops a still-active fixture before temporary SD files are restored."""

    try:
        if _play_status(status, record) == b"|":
            return
        control.send(GENERAL_COMMAND, b"abort 1")
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if _play_status(status, record) == b"|":
                return
            time.sleep(0.05)
        pytest.fail("streamed play did not stop after the fixture abort")
    except Exception as error:
        pytest.fail(f"failed to stop streamed play before SD cleanup: {error}")


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.controller
@pytest.mark.sd
@pytest.mark.tcp
@pytest.mark.requirement("ROUTE-012")
@pytest.mark.requirement("ROUTE-013")
@pytest.mark.requirement("PLAY-001")
@pytest.mark.requirement("PLAY-003")
@pytest.mark.requirement("PLAY-005")
@pytest.mark.requirement("PLAY-010")
@pytest.mark.requirement("PLAY-011")
@pytest.mark.requirement("PLAY-012")
@pytest.mark.requirement("PLAY-015")
@pytest.mark.requirement("PLAY-017")
@pytest.mark.requirement("PLAY-018")
@pytest.mark.requirement("PLAY-021")
@pytest.mark.requirement("UART-003")
def test_physical_comment_only_streamed_play_roundtrip(
    tcp_host: str,
    hil_evidence,
) -> None:
    """Streams comments through the real controller without machine commands."""

    _require_physical_playback()
    control = TcpProtocolClient(tcp_host)
    status = TcpProtocolClient(tcp_host)
    path = f"/sd/Z1PLAY{uuid.uuid4().hex[:4].upper()}.NC"
    line_count = int(os.getenv("Z1_HIL_PLAY_LINE_COUNT", "128"))
    assert line_count > 0
    # Comments are parsed but cannot command axes, spindle, tool, or accessories.
    content = b"".join(
        f"; Z1 ESP32 streamed-play HIL line {line:04d}\n".encode("ascii")
        for line in range(line_count)
    )
    expected_active = (
        path.encode("ascii")
        + b"|"
        + hashlib.md5(content).hexdigest().encode("ascii")
    )

    try:
        before_status = _idle_status(status)
        before_coordinates = _coordinates(before_status)
        with temporary_file_replacement(control, path, content):
            try:
                started_at = time.monotonic()
                control.send(GENERAL_COMMAND, f"play {path}".encode("ascii"))

                saw_running = False
                saw_stopped_after_running = False
                completed_at: float | None = None
                play_observations: list[bytes] = []
                deadline = time.monotonic() + _PLAY_TIMEOUT_SECONDS
                while time.monotonic() < deadline:
                    payload = _play_status(status, hil_evidence)
                    observed_at = time.monotonic()
                    play_observations.append(payload)
                    if payload == expected_active:
                        saw_running = True
                    elif payload == b"|" and saw_running:
                        saw_stopped_after_running = True
                        completed_at = observed_at
                        break
                    else:
                        assert payload in {b"|", expected_active}, payload
                    time.sleep(_PLAY_STATUS_INTERVAL_SECONDS)

                assert saw_running, play_observations
                assert saw_stopped_after_running, play_observations
                assert completed_at is not None
                elapsed_seconds = completed_at - started_at
                hil_evidence(
                    {
                        "operation": "comment-only-streamed-play-throughput",
                        "line_count": line_count,
                        "content_bytes": len(content),
                        "elapsed_seconds": elapsed_seconds,
                        "seconds_per_line": elapsed_seconds / line_count,
                        "lines_per_second": line_count / elapsed_seconds,
                    }
                )
            finally:
                _abort_active_play(control, status, hil_evidence)

        after_status = _idle_status(status)
        after_coordinates = _coordinates(after_status)
        hil_evidence(
            {
                "operation": "movement-free-coordinate-check",
                "before": {
                    key.decode(): value for key, value in before_coordinates.items()
                },
                "after": {
                    key.decode(): value for key, value in after_coordinates.items()
                },
            }
        )
        assert after_coordinates == before_coordinates
    finally:
        control.close()
        status.close()
