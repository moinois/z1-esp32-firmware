"""Verifies LPC-originated streamed-play goto handling on the mock target."""

from __future__ import annotations

import os
import re

import pytest

from tests.hardware.hil_file_transfer import temporary_file_replacement
from tests.hardware.hil_protocol import GENERAL_COMMAND


PLAY_STATUS = 0xB7
CONSOLE_MESSAGE = 0x90
_GOTO_PROGRESS = re.compile(rb"MOCK:GOTO:F7:(\d+),(\d+),(\d+)\n")


def _crc16_ccitt(data: bytes) -> int:
    """Returns the zero-initialized CRC-16/CCITT used for play paths."""

    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (
                crc << 1
            ) & 0xFFFF
    return crc


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.tcp
@pytest.mark.controller
@pytest.mark.sd
@pytest.mark.requirement("PLAY-019")
@pytest.mark.requirement("PLAY-020")
def test_mock_controller_goto_scans_prepared_file(protocol_client) -> None:
    """Routes one controlled 0xf6 from the mock LPC through playback."""

    assert os.getenv("Z1_HIL_MOCK_CONTROLLER") == "1"
    assert os.getenv("Z1_ALLOW_MUTATION") == "1"
    path = "/sd/HILGOTO.GCO"
    content = b"first\nsecond\nthird\n"
    identifier = _crc16_ccitt(path.encode("utf-8"))

    with temporary_file_replacement(protocol_client, path, content):
        prepared = protocol_client.exchange(
            GENERAL_COMMAND, f"play {path}".encode("ascii"), 5.0
        )
        assert any(
            frame.frame_type == PLAY_STATUS and frame.payload == b"|"
            for frame in prepared
        ), prepared

        responses = protocol_client.exchange(
            GENERAL_COMMAND,
            f"mock-command goto {identifier} 2".encode("ascii"),
            3.0,
        )
        progress = [
            match
            for frame in responses
            if frame.frame_type == CONSOLE_MESSAGE
            for match in [_GOTO_PROGRESS.fullmatch(frame.payload)]
            if match is not None
        ]
        assert progress, responses
        assert tuple(int(value) for value in progress[-1].groups()) == (
            identifier,
            2,
            len(b"first\nsecond\n"),
        )

        stopped = protocol_client.exchange(
            GENERAL_COMMAND, b"mock-command play-cancel", 2.0
        )
        assert any(
            frame.frame_type == GENERAL_COMMAND
            and frame.payload == b"play-cancel"
            for frame in stopped
        ), stopped
