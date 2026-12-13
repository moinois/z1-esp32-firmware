"""Movement-free streamed-play integration checks on a physical Makera Z1."""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import sys
import time
import uuid

import pytest

from tests.hardware.hil_file_transfer import (
    FILE_CANCEL,
    FILE_COMMAND,
    FILE_MD5,
    download_file,
    temporary_file_replacement,
    upload_file,
)
from tests.hardware.hil_protocol import (
    GENERAL_COMMAND,
    SINGLE_COMMAND,
    ReceivedFrame,
    TcpProtocolClient,
)


PLAY_STATUS = 0xB7
MACHINE_STATUS = 0x81
_STATUS_COORDINATE = re.compile(rb"\|(MPos|WPos):([^|>]+)")
_RUNTIME_COUNTERS = re.compile(
    rb"sys-time-data = [^,]+,(\d+),(\d+)\n\Z"
)
_STORAGE_USAGE = re.compile(rb"\|E:\d,\d,\d,(\d+),(\d+)\|")
_CONTROLLER_RX_ALARM = (
    b"ALARM: Mainboard did not receive a status response from the CTRL"
)
_PLAY_TIMEOUT_SECONDS = 90.0
_PLAY_STATUS_INTERVAL_SECONDS = 0.25
_AXIS_NAMES = "XYZAB"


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


def _connected_axis_indices() -> tuple[int, ...]:
    """Returns explicitly declared physical axes for no-motion assertions."""

    declared = os.getenv("Z1_HIL_CONNECTED_AXES")
    if declared is None:
        pytest.skip(
            "movement-free coordinate checks require Z1_HIL_CONNECTED_AXES"
        )
    axes = declared.upper()
    assert axes and len(set(axes)) == len(axes), axes
    assert set("XYZ").issubset(axes), axes
    assert all(axis in _AXIS_NAMES for axis in axes), axes
    return tuple(_AXIS_NAMES.index(axis) for axis in axes)


def _assert_connected_axes_unchanged(
    before: dict[bytes, tuple[float, ...]],
    after: dict[bytes, tuple[float, ...]],
    connected_indices: tuple[int, ...],
) -> None:
    """Requires exact stability only for physically connected fixture axes."""

    for coordinate_kind in (b"MPos", b"WPos"):
        for index in connected_indices:
            assert after[coordinate_kind][index] == before[coordinate_kind][index], (
                coordinate_kind,
                _AXIS_NAMES[index],
                before[coordinate_kind][index],
                after[coordinate_kind][index],
            )


def _require_recording_storage_headroom(status: bytes) -> None:
    """Avoids a fixture-triggered recording near the retention threshold."""

    match = _STORAGE_USAGE.search(status)
    assert match is not None, status
    used_mib, total_mib = int(match.group(1)), int(match.group(2))
    if total_mib in {0, 1234} or used_mib == 1234:
        pytest.skip("physical recording requires available SD capacity telemetry")
    if used_mib * 100 >= total_mib * 60:
        pytest.skip(
            "physical recording requires SD use below 60 percent so the "
            "fixture cannot approach the 65-percent retention threshold"
        )


def _require_uninitialized_camera(tcp_host: str) -> None:
    """Proves the physical camera driver has not been initialized this boot."""

    connection = http.client.HTTPConnection(tcp_host, 80, timeout=5.0)
    try:
        connection.request(
            "POST",
            "/api/camera/resolution",
            body=b'{"resolution":10}',
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        body = response.read()
    finally:
        connection.close()
    if response.status == 200:
        pytest.skip("camera was already initialized during this boot")
    assert (response.status, body) == (500, b"Failed to set framesize")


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


def _wait_for_play_payload(
    client: TcpProtocolClient,
    expected: bytes,
    record,
    timeout_seconds: float = 15.0,
) -> list[bytes]:
    """Polls the public play status until one exact lifecycle state appears."""

    observations: list[bytes] = []
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        payload = _play_status(client, record)
        observations.append(payload)
        if payload == expected:
            return observations
        time.sleep(0.05)
    pytest.fail(f"streamed play did not expose {expected!r}: {observations!r}")


def _runtime_counters(client: TcpProtocolClient, record) -> tuple[int, int]:
    """Returns persisted power-on and streamed-play machine seconds."""

    frames = client.exchange(GENERAL_COMMAND, b"sys-time", 5.0)
    _record_frames(record, "streamed-play-runtime", frames)
    matches = [
        frame for frame in frames
        if frame.frame_type == 0x90 and _RUNTIME_COUNTERS.fullmatch(frame.payload)
    ]
    assert len(matches) == 1, [
        (hex(frame.frame_type), frame.payload) for frame in frames
    ]
    match = _RUNTIME_COUNTERS.fullmatch(matches[0].payload)
    assert match is not None
    return int(match.group(1)), int(match.group(2))


def _video_names(client: TcpProtocolClient) -> set[str]:
    """Returns visible entries from the recording directory."""

    frames = client.exchange(GENERAL_COMMAND, b"ls /sd/videos", 5.0)
    listing = b"".join(
        frame.payload for frame in frames if frame.frame_type == 0x83
    )
    return {
        line.decode("utf-8", errors="strict").removesuffix("/")
        for line in listing.split(b"\r\n")
        if line
    }


def _remove_path(client: TcpProtocolClient, path: str) -> None:
    """Removes one fixture artifact and requires successful cleanup."""

    frames = client.exchange(
        GENERAL_COMMAND, f"rm {path}".encode("utf-8"), 5.0
    )
    assert any(frame.frame_type == 0x84 for frame in frames), [
        (hex(frame.frame_type), frame.payload) for frame in frames
    ]


def _validate_recorded_avi(
    data: bytes, *, require_frames: bool = True
) -> dict[str, int]:
    """Validates the physical recording against AVI-010 through AVI-013."""

    def little_u32(offset: int) -> int:
        assert offset + 4 <= len(data), (offset, len(data))
        return int.from_bytes(data[offset:offset + 4], "little")

    assert len(data) >= 224
    assert data[0:4] == b"RIFF"
    assert little_u32(4) == len(data) - 8
    assert data[8:12] == b"AVI "
    assert data[12:16] == b"LIST" and little_u32(16) == 0xC0
    assert data[20:24] == b"hdrl"
    assert data[24:28] == b"avih" and little_u32(28) == 0x38
    assert little_u32(32) == 100000
    assert little_u32(40) == 0x800 and little_u32(44) == 0x810
    frame_count = little_u32(48)
    if require_frames:
        assert frame_count > 0
    assert little_u32(56) == 1 and little_u32(60) == 0x800
    assert data[88:92] == b"LIST" and little_u32(92) == 0x74
    assert data[96:100] == b"strl"
    assert data[100:104] == b"strh" and little_u32(104) == 0x38
    assert data[108:112] == b"vids" and data[112:116] == b"MJPG"
    assert little_u32(128) == 1 and little_u32(132) == 10
    assert little_u32(140) == frame_count and little_u32(148) == 0x0C
    assert data[164:168] == b"strf" and little_u32(168) == 0x28
    assert little_u32(172) == 0x28
    assert int.from_bytes(data[184:186], "little") == 1
    assert int.from_bytes(data[186:188], "little") == 24
    assert data[188:192] == b"MJPG"
    assert data[212:216] == b"LIST" and data[220:224] == b"movi"

    offset = 224
    frames: list[tuple[int, int]] = []
    for _ in range(frame_count):
        assert data[offset:offset + 4] == b"00dc", offset
        jpeg_size = little_u32(offset + 4)
        jpeg = data[offset + 8:offset + 8 + jpeg_size]
        assert len(jpeg) == jpeg_size
        assert jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9")
        relative_offset = offset - 220
        frames.append((relative_offset, jpeg_size))
        padding = 2048 - (jpeg_size % 2048)
        padding_start = offset + 8 + jpeg_size
        assert data[padding_start:padding_start + padding] == bytes(padding)
        offset = padding_start + padding

    assert data[offset:offset + 4] == b"idx1"
    assert little_u32(offset + 4) == frame_count * 16
    index = offset + 8
    for expected_offset, expected_size in frames:
        assert data[index:index + 4] == b"00dc"
        assert little_u32(index + 4) == 0x10
        assert little_u32(index + 8) == expected_offset
        assert little_u32(index + 12) == expected_size
        index += 16
    assert index == len(data)
    assert little_u32(216) == offset - 224
    return {
        "bytes": len(data),
        "frames": frame_count,
        "width": little_u32(64),
        "height": little_u32(68),
    }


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
@pytest.mark.requirement("RUN-033")
@pytest.mark.requirement("RUN-034")
def test_physical_comment_only_streamed_play_roundtrip(
    tcp_host: str,
    hil_evidence,
) -> None:
    """Streams comments through the real controller without machine commands."""

    _require_physical_playback()
    control = TcpProtocolClient(tcp_host)
    status = TcpProtocolClient(tcp_host)
    connected_indices = _connected_axis_indices()
    path = f"/sd/Z1PLAY{uuid.uuid4().hex[:4].upper()}.NC"
    line_count = int(os.getenv("Z1_HIL_PLAY_LINE_COUNT", "512"))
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
        runtime_before = _runtime_counters(status, hil_evidence)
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
        runtime_deadline = time.monotonic() + 5.0
        runtime_after = _runtime_counters(status, hil_evidence)
        while (
            runtime_after[1] <= runtime_before[1]
            and time.monotonic() < runtime_deadline
        ):
            time.sleep(0.1)
            runtime_after = _runtime_counters(status, hil_evidence)
        hil_evidence(
            {
                "operation": "movement-free-coordinate-check",
                "before": {
                    key.decode(): value for key, value in before_coordinates.items()
                },
                "after": {
                    key.decode(): value for key, value in after_coordinates.items()
                },
                "runtime_before": runtime_before,
                "runtime_after": runtime_after,
                "connected_axes": [
                    _AXIS_NAMES[index] for index in connected_indices
                ],
            }
        )
        _assert_connected_axes_unchanged(
            before_coordinates, after_coordinates, connected_indices
        )
        assert runtime_after[0] > runtime_before[0]
        assert runtime_after[1] > runtime_before[1]
    finally:
        control.close()
        status.close()


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.controller
@pytest.mark.sd
@pytest.mark.tcp
@pytest.mark.requirement("OWN-001")
@pytest.mark.requirement("OWN-005")
@pytest.mark.requirement("OWN-006")
@pytest.mark.requirement("OWN-007")
def test_streamed_play_ownership_isolated_and_released_on_disconnect(
    tcp_host: str,
    hil_evidence,
) -> None:
    """Exercises competing play, file ownership, and disconnect release."""

    _require_physical_playback()
    connected_indices = _connected_axis_indices()
    suffix = uuid.uuid4().hex[:4].upper()
    primary_path = f"/sd/Z1OWN{suffix}A.NC"
    missing_one = f"/sd/Z1OWN{suffix}M1.NC"
    missing_two = f"/sd/Z1OWN{suffix}M2.NC"
    primary_content = b"".join(
        f"; ownership primary line {line:04d}\n".encode("ascii")
        for line in range(2048)
    )
    primary_active = (
        primary_path.encode("ascii")
        + b"|"
        + hashlib.md5(primary_content).hexdigest().encode("ascii")
    )
    open_error = b"Error:open file failed[P0]"

    setup = TcpProtocolClient(tcp_host)
    uploaded_paths: list[str] = []
    player: TcpProtocolClient | None = None
    competitor: TcpProtocolClient | None = None
    transfer: TcpProtocolClient | None = None
    status: TcpProtocolClient | None = None
    try:
        upload_file(setup, primary_path, primary_content)
        uploaded_paths.append(primary_path)
        setup.close()

        player = TcpProtocolClient(tcp_host)
        competitor = TcpProtocolClient(tcp_host)
        transfer = TcpProtocolClient(tcp_host)
        status = TcpProtocolClient(tcp_host)
        before_coordinates = _coordinates(_idle_status(status))

        # Retain a download owner without consuming its first data phase. Play
        # must remain independently claimable by another physical connection.
        transfer.send(FILE_COMMAND, f"download {primary_path}".encode("ascii"))
        transfer_start = transfer.receive(
            5.0, terminal_types=frozenset({FILE_MD5, FILE_CANCEL})
        )
        _record_frames(hil_evidence, "retained-download-owner", transfer_start)
        assert any(frame.frame_type == FILE_MD5 for frame in transfer_start), [
            (hex(frame.frame_type), frame.payload) for frame in transfer_start
        ]

        player.send(GENERAL_COMMAND, f"play {primary_path}".encode("ascii"))
        prepared = player.receive(
            2.0, terminal_types=frozenset({PLAY_STATUS})
        )
        _record_frames(hil_evidence, "primary-play-preparation", prepared)
        assert _payload_for(prepared, PLAY_STATUS) == b"|"
        _wait_for_play_payload(status, primary_active, hil_evidence)

        competitor.send(GENERAL_COMMAND, f"play {missing_one}".encode("ascii"))
        competing_responses = competitor.receive(0.75)
        _record_frames(
            hil_evidence, "competing-play-responses", competing_responses
        )
        assert not competing_responses, [
            (hex(frame.frame_type), frame.payload) for frame in competing_responses
        ]
        retained = _wait_for_play_payload(
            status, primary_active, hil_evidence, timeout_seconds=2.0
        )

        cancelled = transfer.exchange_until(
            FILE_CANCEL,
            b"",
            frozenset({FILE_CANCEL}),
            3.0,
        )
        _record_frames(hil_evidence, "release-download-owner", cancelled)
        assert any(frame.frame_type == FILE_CANCEL for frame in cancelled)
        _wait_for_play_payload(
            status, primary_active, hil_evidence, timeout_seconds=2.0
        )

        # Disconnect is the public release event for the physical play owner.
        player.close()
        player = None
        time.sleep(0.25)
        competitor.send(GENERAL_COMMAND, f"play {missing_one}".encode("ascii"))
        accepted_failure = competitor.receive(
            3.0, terminal_types=frozenset({0x90})
        )
        _record_frames(
            hil_evidence, "accepted-open-failure-after-disconnect", accepted_failure
        )
        assert any(
            frame.frame_type == 0x90 and frame.payload == open_error
            for frame in accepted_failure
        ), [(hex(frame.frame_type), frame.payload) for frame in accepted_failure]

        # OWN-007 retains the accepted claimant despite the failed local open.
        # A third physical connection must therefore still be suppressed.
        status.send(GENERAL_COMMAND, f"play {missing_two}".encode("ascii"))
        retained_after_failure = status.receive(0.75)
        _record_frames(
            hil_evidence,
            "competing-play-after-open-failure",
            retained_after_failure,
        )
        assert not any(
            frame.frame_type == PLAY_STATUS or frame.payload == open_error
            for frame in retained_after_failure
        ), [
            (hex(frame.frame_type), frame.payload)
            for frame in retained_after_failure
        ]

        time.sleep(1.1)
        competitor.close()
        competitor = None
        time.sleep(0.25)
        status.send(GENERAL_COMMAND, f"play {missing_two}".encode("ascii"))
        released_failure = status.receive(
            3.0, terminal_types=frozenset({0x90})
        )
        _record_frames(
            hil_evidence, "accepted-open-failure-after-second-disconnect",
            released_failure,
        )
        assert any(
            frame.frame_type == 0x90 and frame.payload == open_error
            for frame in released_failure
        ), [(hex(frame.frame_type), frame.payload) for frame in released_failure]
        status.close()
        status = None

        _wait_for_play_payload(transfer, b"|", hil_evidence)

        after_coordinates = _coordinates(_idle_status(transfer))
        _assert_connected_axes_unchanged(
            before_coordinates, after_coordinates, connected_indices
        )
        hil_evidence({
            "operation": "streamed-play-ownership",
            "file_owner_coexisted_with_play": True,
            "competing_play_response_count": len(competing_responses),
            "retained_primary_observations": len(retained),
            "open_failure_claim_retained": True,
            "disconnect_release_count": 2,
            "connected_axes": [
                _AXIS_NAMES[index] for index in connected_indices
            ],
        })
    finally:
        body_failed = sys.exc_info()[0] is not None
        try:
            if transfer is not None:
                transfer.exchange(FILE_CANCEL, b"", 2.0)
                _abort_active_play(transfer, transfer, hil_evidence)
        finally:
            setup.close()
            for client in (player, competitor, transfer, status):
                if client is not None:
                    client.close()
            cleanup = TcpProtocolClient(tcp_host)
            try:
                cleanup_errors: list[str] = []
                for path in uploaded_paths:
                    try:
                        _remove_path(cleanup, path)
                    except Exception as error:
                        cleanup_errors.append(f"{path}: {error}")
                if cleanup_errors:
                    hil_evidence({
                        "operation": "streamed-play-ownership-cleanup",
                        "errors": cleanup_errors,
                    })
                    if not body_failed:
                        raise AssertionError(cleanup_errors)
            finally:
                cleanup.close()


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.timeout(180)
@pytest.mark.controller
@pytest.mark.camera
@pytest.mark.sd
@pytest.mark.tcp
@pytest.mark.requirement("LIVE-010")
@pytest.mark.requirement("REC-001")
@pytest.mark.requirement("REC-002")
@pytest.mark.requirement("REC-007")
@pytest.mark.requirement("REC-008")
@pytest.mark.requirement("REC-009")
@pytest.mark.requirement("RUN-050")
def test_recording_before_camera_initialization_preserves_comment_play(
    tcp_host: str,
    hil_evidence,
) -> None:
    """Treats pre-LIVE-010 capture as failure without disrupting the LPC."""

    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    _require_physical_playback()
    _require_uninitialized_camera(tcp_host)
    control = TcpProtocolClient(tcp_host)
    status = TcpProtocolClient(tcp_host)
    machine_status = TcpProtocolClient(tcp_host)
    connected_indices = _connected_axis_indices()
    suffix = uuid.uuid4().hex[:6].upper()
    base = f"Z1PRE{suffix}"
    source_path = f"/sd/{base}.NC"
    content = b"".join(
        f"; Z1 ESP32 pre-camera recording line {line:04d}\n".encode("ascii")
        for line in range(512)
    )
    expected_prefix = f"{base}-"
    created_names: set[str] = set()

    try:
        before_status = _idle_status(status)
        _require_recording_storage_headroom(before_status)
        before_coordinates = _coordinates(before_status)
        names_before = _video_names(control)
        with temporary_file_replacement(control, source_path, content):
            enabled = control.exchange(GENERAL_COMMAND, b"M951", 5.0)
            assert any(
                frame.frame_type == GENERAL_COMMAND and frame.payload == b"ok\n"
                for frame in enabled
            )
            try:
                control.send(
                    GENERAL_COMMAND, f"play {source_path}".encode("ascii")
                )
                saw_running = False
                recording_active_samples = 0
                deadline = time.monotonic() + _PLAY_TIMEOUT_SECONDS
                while time.monotonic() < deadline:
                    payload = _play_status(status, hil_evidence)
                    status_frames = machine_status.exchange(
                        SINGLE_COMMAND, b"?", 5.0
                    )
                    _record_frames(
                        hil_evidence,
                        "pre-camera-recording-machine-status",
                        status_frames,
                    )
                    machine_payload = _payload_for(status_frames, MACHINE_STATUS)
                    machine_state = (
                        machine_payload[1:].partition(b"|")[0]
                        if machine_payload.startswith(b"<")
                        else b""
                    )
                    if machine_state == b"Alarm":
                        control_frames = control.receive(1.0)
                        _record_frames(
                            hil_evidence,
                            "pre-camera-recording-controller-output",
                            control_frames,
                        )
                        pytest.fail(
                            "controller entered Alarm during pre-camera "
                            f"recording play: {control_frames!r}"
                        )
                    if b"|E:0,1,1," in machine_payload:
                        recording_active_samples += 1
                    if payload != b"|":
                        saw_running = True
                    elif saw_running:
                        break
                    time.sleep(_PLAY_STATUS_INTERVAL_SECONDS)
                assert saw_running
                assert recording_active_samples >= 3
                assert payload == b"|"
            finally:
                stopped = control.exchange(GENERAL_COMMAND, b"M952", 5.0)
                assert any(
                    frame.frame_type == GENERAL_COMMAND
                    and frame.payload == b"ok\n"
                    for frame in stopped
                )
                _abort_active_play(control, status, hil_evidence)

            # The physical fixture has no interval override, so REC-009 closes
            # its zero-frame segment after 31 one-second inactive intervals.
            time.sleep(35.0)
            names_after = _video_names(control)
            created_names = {
                name for name in names_after - names_before
                if name.startswith(expected_prefix) and name.endswith(".avi")
            }
            assert len(created_names) <= 1, created_names
            recording_path: str | None = None
            summary: dict[str, int] | None = None
            if created_names:
                recording_name = next(iter(created_names))
                assert re.fullmatch(
                    rf"{re.escape(base)}-\d{{8}}_\d{{6}}\.avi", recording_name
                )
                recording_path = f"/sd/videos/{recording_name}"
                summary = _validate_recorded_avi(
                    download_file(control, recording_path, verify_md5=False),
                    require_frames=False,
                )
                assert summary["frames"] == 0, summary

        after_status = _idle_status(status)
        _assert_connected_axes_unchanged(
            before_coordinates, _coordinates(after_status), connected_indices
        )
        hil_evidence(
            {
                "operation": "pre-camera-recording-comment-play",
                "source_path": source_path,
                "camera_initialized": False,
                "recording_active_samples": recording_active_samples,
                "recording_path": recording_path,
                "avi_summary": summary,
            }
        )
    finally:
        try:
            control.exchange(GENERAL_COMMAND, b"M952", 5.0)
        except Exception:
            pass
        try:
            created_names.update(
                name for name in _video_names(control)
                if name.startswith(expected_prefix) and name.endswith(".avi")
            )
        except Exception:
            pass
        for name in created_names:
            _remove_path(control, f"/sd/videos/{name}")
        control.close()
        status.close()
        machine_status.close()


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.timeout(180)
@pytest.mark.controller
@pytest.mark.camera
@pytest.mark.sd
@pytest.mark.tcp
@pytest.mark.requirement("AVI-010")
@pytest.mark.requirement("AVI-011")
@pytest.mark.requirement("AVI-012")
@pytest.mark.requirement("AVI-013")
@pytest.mark.requirement("REC-002")
@pytest.mark.requirement("REC-003")
@pytest.mark.requirement("REC-004")
@pytest.mark.requirement("REC-005")
@pytest.mark.requirement("REC-006")
@pytest.mark.requirement("REC-007")
@pytest.mark.requirement("REC-008")
@pytest.mark.requirement("REC-009")
@pytest.mark.requirement("REC-010")
def test_physical_comment_play_records_named_valid_avi(
    tcp_host: str,
    hil_evidence,
    physical_camera_fixture: None,
) -> None:
    """Records camera frames during movement-free play and validates the AVI."""

    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    _require_physical_playback()
    control = TcpProtocolClient(tcp_host)
    status = TcpProtocolClient(tcp_host)
    machine_status = TcpProtocolClient(tcp_host)
    connected_indices = _connected_axis_indices()
    suffix = uuid.uuid4().hex[:6].upper()
    base = f"Z1REC{suffix}"
    source_path = f"/sd/{base}.NC"
    content = b"".join(
        f"; Z1 ESP32 recording HIL line {line:04d}\n".encode("ascii")
        for line in range(256)
    )
    expected_prefix = f"{base}-"
    created_names: set[str] = set()

    try:
        before_status = _idle_status(status)
        _require_recording_storage_headroom(before_status)
        before_coordinates = _coordinates(before_status)
        names_before = _video_names(control)
        with temporary_file_replacement(control, source_path, content):
            enabled = control.exchange(GENERAL_COMMAND, b"M951", 5.0)
            assert any(
                frame.frame_type == GENERAL_COMMAND and frame.payload == b"ok\n"
                for frame in enabled
            )
            try:
                control.send(
                    GENERAL_COMMAND, f"play {source_path}".encode("ascii")
                )
                saw_running = False
                deadline = time.monotonic() + _PLAY_TIMEOUT_SECONDS
                while time.monotonic() < deadline:
                    payload = _play_status(status, hil_evidence)
                    status_frames = machine_status.exchange(
                        SINGLE_COMMAND, b"?", 5.0
                    )
                    _record_frames(
                        hil_evidence, "recording-machine-status", status_frames
                    )
                    machine_payload = _payload_for(status_frames, MACHINE_STATUS)
                    machine_state = (
                        machine_payload[1:].partition(b"|")[0]
                        if machine_payload.startswith(b"<")
                        else b""
                    )
                    if machine_state == b"Alarm":
                        control_frames = control.receive(1.0)
                        _record_frames(
                            hil_evidence,
                            "recording-play-controller-output",
                            control_frames,
                        )
                        pytest.fail(
                            "controller entered Alarm during comment-only "
                            f"recording play: {control_frames!r}"
                        )
                    if payload != b"|":
                        saw_running = True
                    elif saw_running:
                        break
                    time.sleep(_PLAY_STATUS_INTERVAL_SECONDS)
                assert saw_running
                assert payload == b"|"
            finally:
                stopped = control.exchange(GENERAL_COMMAND, b"M952", 5.0)
                assert any(
                    frame.frame_type == GENERAL_COMMAND
                    and frame.payload == b"ok\n"
                    for frame in stopped
                )
                _abort_active_play(control, status, hil_evidence)

            close_deadline = time.monotonic() + 90.0
            while time.monotonic() < close_deadline:
                names_after = _video_names(control)
                created_names = {
                    name for name in names_after - names_before
                    if name.startswith(expected_prefix) and name.endswith(".avi")
                }
                if created_names:
                    break
                time.sleep(1.0)
            assert len(created_names) == 1, created_names
            recording_name = next(iter(created_names))
            assert re.fullmatch(
                rf"{re.escape(base)}-\d{{8}}_\d{{6}}\.avi", recording_name
            )
            recording_path = f"/sd/videos/{recording_name}"
            avi = download_file(control, recording_path, verify_md5=False)
            summary = _validate_recorded_avi(avi)
            hil_evidence(
                {
                    "operation": "movement-free-physical-recording",
                    "source_path": source_path,
                    "recording_path": recording_path,
                    **summary,
                }
            )

        after_status = _idle_status(status)
        _assert_connected_axes_unchanged(
            before_coordinates, _coordinates(after_status), connected_indices
        )
    finally:
        try:
            control.exchange(GENERAL_COMMAND, b"M952", 5.0)
        except Exception:
            pass
        try:
            created_names.update(
                name for name in _video_names(control)
                if name.startswith(expected_prefix) and name.endswith(".avi")
            )
        except Exception:
            pass
        for name in created_names:
            _remove_path(control, f"/sd/videos/{name}")
        control.close()
        status.close()
        machine_status.close()


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.controller
@pytest.mark.sd
@pytest.mark.tcp
@pytest.mark.requirement("STAT-006")
@pytest.mark.requirement("REC-001")
@pytest.mark.requirement("REC-002")
@pytest.mark.requirement("RUN-050")
def test_stopped_play_with_retained_progress_exposes_controller_running_status(
    tcp_host: str,
    hil_evidence,
) -> None:
    """Isolates controller-running recording after streamed play has stopped."""

    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    _require_physical_playback()
    control = TcpProtocolClient(tcp_host)
    status = TcpProtocolClient(tcp_host)
    base = f"Z1CTRL{uuid.uuid4().hex[:6].upper()}"
    source_path = f"/sd/{base}.NC"
    content = b"".join(
        f"; Z1 ESP32 retained controller progress {line:04d}\n".encode(
            "ascii"
        )
        for line in range(64)
    )
    expected_prefix = f"{base}-"
    created_names: set[str] = set()
    recording_was_enabled = False
    cleanup_waited = False

    try:
        disabled = control.exchange(GENERAL_COMMAND, b"M952", 5.0)
        assert any(
            frame.frame_type == GENERAL_COMMAND and frame.payload == b"ok\n"
            for frame in disabled
        )
        idle_status = _idle_status(status)
        if b"|P:" in idle_status:
            pytest.skip(
                "controller retains an earlier running marker; power-cycle "
                "the fixture before isolating a new progress transition"
            )
        assert b"|E:0,0,0," in idle_status, idle_status
        _require_recording_storage_headroom(idle_status)
        names_before = _video_names(control)

        with temporary_file_replacement(control, source_path, content):
            control.send(
                GENERAL_COMMAND, f"play {source_path}".encode("ascii")
            )
            saw_running = False
            deadline = time.monotonic() + _PLAY_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                play_payload = _play_status(status, hil_evidence)
                if play_payload != b"|":
                    saw_running = True
                elif saw_running:
                    break
                time.sleep(_PLAY_STATUS_INTERVAL_SECONDS)
            assert saw_running
            assert play_payload == b"|"
            _abort_active_play(control, status, hil_evidence)

            retained_status = _idle_status(status)
            if b"|P:" not in retained_status:
                pytest.skip(
                    "controller cleared its progress marker when play stopped"
                )
            assert b"|E:0,0,0," in retained_status, retained_status
            assert _play_status(status, hil_evidence) == b"|"

            enabled = control.exchange(GENERAL_COMMAND, b"M951", 5.0)
            assert any(
                frame.frame_type == GENERAL_COMMAND
                and frame.payload == b"ok\n"
                for frame in enabled
            )
            recording_was_enabled = True
            active_status = _idle_status(status)
            assert b"|P:" in active_status, active_status
            assert b"|E:0,1,1," in active_status, active_status
            assert _play_status(status, hil_evidence) == b"|"

            stopped = control.exchange(GENERAL_COMMAND, b"M952", 5.0)
            assert any(
                frame.frame_type == GENERAL_COMMAND
                and frame.payload == b"ok\n"
                for frame in stopped
            )
            final_status = _idle_status(status)
            assert b"|P:" in final_status, final_status
            assert b"|E:0,0,0," in final_status, final_status

            # A recording segment may already have opened before M952. Keep
            # the source path stable until REC-009 has closed that segment,
            # then remove any unique fixture artifact without relying on its
            # camera-frame count.
            time.sleep(35.0)
            cleanup_waited = True
            names_after = _video_names(control)
            created_names = {
                name for name in names_after - names_before
                if name.startswith(expected_prefix) and name.endswith(".avi")
            }
            assert len(created_names) <= 1, created_names
            hil_evidence(
                {
                    "operation": "retained-controller-progress-recording-status",
                    "source_path": source_path,
                    "streamed_play_status": play_payload.decode("ascii"),
                    "retained_status": retained_status.decode("ascii"),
                    "active_status": active_status.decode("ascii"),
                    "final_status": final_status.decode("ascii"),
                    "recording_artifacts": sorted(created_names),
                }
            )
    finally:
        try:
            control.exchange(GENERAL_COMMAND, b"M952", 5.0)
        except Exception:
            pass
        if recording_was_enabled and not cleanup_waited:
            time.sleep(35.0)
        try:
            created_names.update(
                name for name in _video_names(control)
                if name.startswith(expected_prefix) and name.endswith(".avi")
            )
        except Exception:
            pass
        for name in created_names:
            _remove_path(control, f"/sd/videos/{name}")
        control.close()
        status.close()
