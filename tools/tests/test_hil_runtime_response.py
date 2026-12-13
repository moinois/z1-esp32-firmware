"""Regression tests for normative runtime-response selection in HIL."""

import re

import pytest

from tests.hardware.hil_protocol import ReceivedFrame
from tests.hardware.test_runtime_and_wifi import _runtime_response


_CLOCK_RESPONSE = re.compile(rb"time = (-?\d+)\r\n\Z")


def test_runtime_response_ignores_unrelated_console_broadcast() -> None:
    frames = [
        ReceivedFrame(0x90, b"ok\n"),
        ReceivedFrame(0x90, b"time = 56\r\n"),
    ]

    assert _runtime_response(frames, _CLOCK_RESPONSE) == b"time = 56\r\n"


def test_runtime_response_rejects_matching_payload_on_wrong_type() -> None:
    frames = [
        ReceivedFrame(0x83, b"time = 56\r\n"),
        ReceivedFrame(0x90, b"ok\n"),
    ]

    with pytest.raises(AssertionError, match="used 0x83, expected 0x90"):
        _runtime_response(frames, _CLOCK_RESPONSE)
