"""Tests bounded SoftAP HIL recovery from permitted response omission."""

from __future__ import annotations

import pytest

from tests.hardware.hil_protocol import ReceivedFrame
from tests.hardware.test_softap_commands import (
    CONSOLE_MESSAGE,
    CONSOLE_RESPONSE_ATTEMPTS,
    GENERAL_COMMAND,
    _console,
)


class _ScriptedClient:
    """Returns one scripted response batch for each repeated exchange."""

    def __init__(self, responses: list[list[ReceivedFrame] | Exception]) -> None:
        self.responses = list(responses)
        self.requests: list[tuple[int, bytes, float]] = []

    def exchange(
        self, frame_type: int, payload: bytes, timeout_seconds: float
    ) -> list[ReceivedFrame]:
        self.requests.append((frame_type, payload, timeout_seconds))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def test_console_retries_the_same_idempotent_command_after_omitted_response() -> None:
    client = _ScriptedClient(
        [[], [ReceivedFrame(CONSOLE_MESSAGE, b"AP enabled\r\n")]]
    )

    assert _console(client, b"ap enable") == "AP enabled\r\n"
    assert client.requests == [
        (GENERAL_COMMAND, b"ap enable", 4.0),
        (GENERAL_COMMAND, b"ap enable", 4.0),
    ]


def test_console_ignores_asynchronous_alarm_after_matching_response() -> None:
    client = _ScriptedClient(
        [
            [
                ReceivedFrame(CONSOLE_MESSAGE, b"M483 param[0]:192.168.8.119\n"),
                ReceivedFrame(CONSOLE_MESSAGE, b"ALARM: controller unavailable\n"),
            ]
        ]
    )

    response = _console(
        client,
        b"M483.0",
        lambda candidate: candidate.startswith("M483 param[0]:"),
    )

    assert response == "M483 param[0]:192.168.8.119\n"
    assert len(client.requests) == 1


def test_console_retries_after_transport_loss_during_radio_mode_change() -> None:
    client = _ScriptedClient(
        [
            TimeoutError("Wi-Fi reconfiguring"),
            [ReceivedFrame(CONSOLE_MESSAGE, b"AP enabled\r\n")],
        ]
    )

    assert _console(client, b"ap enable") == "AP enabled\r\n"
    assert len(client.requests) == 2


def test_console_still_fails_when_every_response_is_omitted() -> None:
    client = _ScriptedClient([[] for _ in range(CONSOLE_RESPONSE_ATTEMPTS)])

    with pytest.raises(pytest.fail.Exception, match="after 3 attempts"):
        _console(client, b"ap enable")
    assert len(client.requests) == CONSOLE_RESPONSE_ATTEMPTS
