"""Tests HIL transport timing, sessions, and diagnostic classification."""

from __future__ import annotations

import socket
import unittest
from unittest.mock import patch

from tests.hardware.hil_protocol import (
    GENERAL_COMMAND,
    TcpProtocolClient,
    UsbProtocolClient,
    UsbTransferError,
    select_protocol_transport,
)
from tools.wifi_provision_protocol import encode_frame


class _UsbTimeoutError(Exception):
    """Represents the timeout type exposed by a minimal fake PyUSB module."""


class _UsbError(Exception):
    """Carries the error attributes used to classify a failed bulk transfer."""

    def __init__(self, message: str, *, errno: int, backend_error_code: int) -> None:
        super().__init__(message)
        self.errno = errno
        self.backend_error_code = backend_error_code


class _FakeUsb:
    """Provides only the PyUSB exception namespace required by the client."""

    class core:
        USBTimeoutError = _UsbTimeoutError
        USBError = _UsbError


class _InputEndpoint:
    """Returns scripted reads while retaining the requested timeout values."""

    wMaxPacketSize = 64

    def __init__(self, reads: list[bytes | Exception]) -> None:
        self.reads = list(reads)
        self.timeouts: list[int] = []

    def read(self, _size: int, *, timeout: int) -> bytes:
        self.timeouts.append(timeout)
        result = self.reads.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class _OutputEndpoint:
    """Records writes or raises one configured transport error."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def write(self, _data: bytes, *, timeout: int) -> None:
        if self.error is not None:
            raise self.error


class _TcpSocket:
    """Records one deterministic TCP session without opening the network."""

    def __init__(self, reads: list[bytes | Exception]) -> None:
        self.reads = list(reads)
        self.sent: list[bytes] = []
        self.closed = False
        self.timeout: float | None = None

    def settimeout(self, timeout: float) -> None:
        self.timeout = timeout

    def sendall(self, payload: bytes) -> None:
        self.sent.append(payload)

    def recv(self, _size: int) -> bytes:
        result = self.reads.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def shutdown(self, _how: int) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def _client(input_endpoint: _InputEndpoint, output_endpoint: _OutputEndpoint) -> UsbProtocolClient:
    """Constructs a client around deterministic endpoints without real USB."""

    client = UsbProtocolClient.__new__(UsbProtocolClient)
    client.device = object()
    client.timeout_ms = 1000
    client.quiescence_timeout_ms = 100
    client.output = output_endpoint
    client.input = input_endpoint
    return client


class HilProtocolTests(unittest.TestCase):
    """Verifies bounded response completion and actionable USB failures."""

    def test_transport_selection_prefers_explicit_tcp_then_available_usb(self) -> None:
        cases = [
            ("auto", True, True, "tcp"),
            ("auto", False, True, "usb"),
            ("auto", False, False, "tcp"),
            ("tcp", False, True, "tcp"),
            ("usb", True, False, "usb"),
        ]
        for requested, explicit_tcp, usb_available, expected in cases:
            with self.subTest(requested=requested, explicit_tcp=explicit_tcp):
                self.assertEqual(
                    select_protocol_transport(
                        requested,
                        explicit_tcp_host=explicit_tcp,
                        native_usb_available=usb_available,
                    ),
                    expected,
                )

    def test_transport_selection_rejects_unknown_value(self) -> None:
        with self.assertRaisesRegex(ValueError, "auto, tcp, or usb"):
            select_protocol_transport(
                "serial",
                explicit_tcp_host=False,
                native_usb_available=False,
            )

    @patch("tests.hardware.hil_protocol._load_usb", return_value=_FakeUsb)
    def test_receive_uses_short_quiescence_timeout_after_first_frame(self, _load) -> None:
        endpoint = _InputEndpoint(
            [
                encode_frame(GENERAL_COMMAND, b"ok"),
                _UsbTimeoutError("quiet"),
            ]
        )
        frames = _client(endpoint, _OutputEndpoint()).receive(3.0)

        self.assertEqual([frame.payload for frame in frames], [b"ok"])
        self.assertEqual(endpoint.timeouts, [1000, 100])

    @patch("tests.hardware.hil_protocol._load_usb", return_value=_FakeUsb)
    def test_receive_keeps_normal_timeout_until_a_complete_frame_exists(self, _load) -> None:
        encoded = encode_frame(GENERAL_COMMAND, b"split")
        endpoint = _InputEndpoint(
            [
                encoded[:4],
                encoded[4:],
                _UsbTimeoutError("quiet"),
            ]
        )
        frames = _client(endpoint, _OutputEndpoint()).receive(3.0)

        self.assertEqual([frame.payload for frame in frames], [b"split"])
        self.assertEqual(endpoint.timeouts, [1000, 1000, 100])

    @patch("tests.hardware.hil_protocol._load_usb", return_value=_FakeUsb)
    def test_receive_returns_immediately_for_terminal_frame(self, _load) -> None:
        endpoint = _InputEndpoint([encode_frame(GENERAL_COMMAND, b"done")])
        frames = _client(endpoint, _OutputEndpoint()).receive(
            3.0, terminal_types=frozenset({GENERAL_COMMAND})
        )

        self.assertEqual([frame.payload for frame in frames], [b"done"])
        self.assertEqual(endpoint.timeouts, [1000])

    @patch("tests.hardware.hil_protocol._load_usb", return_value=_FakeUsb)
    def test_receive_ignores_quiet_gap_after_nonterminal_frame(self, _load) -> None:
        endpoint = _InputEndpoint(
            [
                encode_frame(0x90, b"previous operation completed"),
                _UsbTimeoutError("quiet between responses"),
                encode_frame(GENERAL_COMMAND, b"current response"),
            ]
        )
        frames = _client(endpoint, _OutputEndpoint()).receive(
            3.0, terminal_types=frozenset({GENERAL_COMMAND})
        )

        self.assertEqual(
            [frame.payload for frame in frames],
            [b"previous operation completed", b"current response"],
        )
        self.assertEqual(endpoint.timeouts, [1000, 100, 100])

    @patch("tests.hardware.hil_protocol._load_usb", return_value=_FakeUsb)
    def test_write_io_error_is_classified_as_stale_handle_candidate(self, _load) -> None:
        client = _client(
            _InputEndpoint([]),
            _OutputEndpoint(_UsbError("I/O error", errno=5, backend_error_code=-1)),
        )

        with self.assertRaises(UsbTransferError) as captured:
            client.send(GENERAL_COMMAND, b"version")

        self.assertEqual(captured.exception.operation, "bulk write")
        self.assertTrue(captured.exception.stale_handle_candidate)
        self.assertIn("fresh USB handle", str(captured.exception))

    @patch("tests.hardware.hil_protocol.socket.create_connection")
    def test_tcp_exchange_uses_and_closes_one_fresh_connection(self, create) -> None:
        connection = _TcpSocket(
            [encode_frame(GENERAL_COMMAND, b"ok"), socket.timeout("quiet")]
        )
        create.return_value = connection

        frames = TcpProtocolClient("z1.test").exchange(
            GENERAL_COMMAND, b"version", 1.0
        )

        self.assertEqual([frame.payload for frame in frames], [b"ok"])
        self.assertEqual(connection.sent, [encode_frame(GENERAL_COMMAND, b"version")])
        self.assertTrue(connection.closed)

    @patch("tests.hardware.hil_protocol.socket.create_connection")
    def test_tcp_split_operations_share_one_persistent_session(self, create) -> None:
        geometry_type = 0xA5
        complete_type = 0xA7
        connection = _TcpSocket(
            [
                encode_frame(geometry_type, b"geometry"),
                encode_frame(complete_type, b"complete"),
            ]
        )
        create.return_value = connection
        client = TcpProtocolClient("z1.test")

        client.send(GENERAL_COMMAND, b"upload")
        geometry = client.exchange_until(
            geometry_type,
            b"request",
            frozenset({geometry_type}),
            1.0,
        )
        client.send_encoded(encode_frame(complete_type, b"data"))
        complete = client.receive(1.0, terminal_types=frozenset({complete_type}))
        client.close()

        self.assertEqual([frame.payload for frame in geometry], [b"geometry"])
        self.assertEqual([frame.payload for frame in complete], [b"complete"])
        self.assertEqual(create.call_count, 1)
        self.assertEqual(
            connection.sent,
            [
                encode_frame(GENERAL_COMMAND, b"upload"),
                encode_frame(geometry_type, b"request"),
                encode_frame(complete_type, b"data"),
            ],
        )
        self.assertTrue(connection.closed)

    @patch("tests.hardware.hil_protocol.socket.create_connection")
    def test_tcp_reset_discards_the_persistent_session(self, create) -> None:
        connection = _TcpSocket([ConnectionResetError("peer reset")])
        create.return_value = connection
        client = TcpProtocolClient("z1.test")
        client.send(GENERAL_COMMAND, b"request")

        with self.assertRaises(ConnectionResetError):
            client.receive(1.0)

        self.assertIsNone(client._connection)
        self.assertTrue(connection.closed)


if __name__ == "__main__":
    unittest.main()
