"""Tests the target HIL file-transfer client without requiring hardware."""

from __future__ import annotations

import hashlib
import unittest
from unittest.mock import call, patch

from tests.hardware.hil_file_transfer import (
    FILE_COMMAND,
    FILE_COMPLETE,
    FILE_DATA,
    FILE_GEOMETRY,
    FILE_MD5,
    FILE_RETRY,
    FILE_SUCCESS,
    OPERATION_FAILURE,
    OPERATION_SUCCESS,
    FileTransferError,
    download_file,
    temporary_file_replacement,
    upload_file,
)
from tests.hardware.hil_protocol import GENERAL_COMMAND, ReceivedFrame


class ScriptedClient:
    """Returns scripted frames while recording every host request."""

    def __init__(self, responses: list[list[ReceivedFrame]]) -> None:
        """Copies the ordered responses consumed by subsequent exchanges."""

        self.responses = list(responses)
        self.requests: list[tuple[int, bytes]] = []

    def exchange(
        self, frame_type: int, payload: bytes, timeout_seconds: float = 3.0
    ) -> list[ReceivedFrame]:
        """Records the request and returns the next scripted response batch."""

        self.requests.append((frame_type, payload))
        return self.responses.pop(0)

    def send(self, frame_type: int, payload: bytes) -> None:
        """Records a response-free packet such as silent upload admission."""

        self.requests.append((frame_type, payload))

    def receive(
        self,
        timeout_seconds: float = 3.0,
        *,
        terminal_types: frozenset[int] | None = None,
    ) -> list[ReceivedFrame]:
        """Returns the next response-only batch."""

        return self.responses.pop(0)


class HilFileTransferTests(unittest.TestCase):
    """Verifies transport-independent upload/download sequencing and retries."""

    def test_temporary_replacement_restores_existing_file_bytes(self) -> None:
        client = ScriptedClient([])
        with (
            patch(
                "tests.hardware.hil_file_transfer.download_file",
                return_value=b"original-log",
            ) as download,
            patch("tests.hardware.hil_file_transfer.upload_file") as upload,
        ):
            with temporary_file_replacement(client, "/sd/serial.log", b""):
                pass

        download.assert_called_once_with(
            client, "/sd/serial.log", verify_md5=False
        )
        self.assertEqual(
            upload.call_args_list,
            [
                call(client, "/sd/serial.log", b""),
                call(client, "/sd/serial.log", b"original-log"),
            ],
        )
        self.assertEqual(client.requests, [])

    def test_temporary_replacement_restores_prior_absence(self) -> None:
        client = ScriptedClient(
            [[ReceivedFrame(OPERATION_SUCCESS, b"ok\r\n")]]
        )
        with (
            patch(
                "tests.hardware.hil_file_transfer.download_file",
                side_effect=FileTransferError(
                    "Error: failed to open file [/sd/serial.log]!"
                ),
            ),
            patch("tests.hardware.hil_file_transfer.upload_file") as upload,
        ):
            with temporary_file_replacement(client, "/sd/serial.log", b""):
                pass

        upload.assert_called_once_with(client, "/sd/serial.log", b"")
        self.assertEqual(
            client.requests,
            [(GENERAL_COMMAND, b"rm /sd/serial.log")],
        )

    def test_temporary_replacement_aborts_on_nonabsence_download_error(self) -> None:
        client = ScriptedClient([])
        with (
            patch(
                "tests.hardware.hil_file_transfer.download_file",
                side_effect=FileTransferError("target transport failed"),
            ),
            patch("tests.hardware.hil_file_transfer.upload_file") as upload,
            self.assertRaisesRegex(FileTransferError, "transport failed"),
        ):
            with temporary_file_replacement(client, "/sd/serial.log", b""):
                pass

        upload.assert_not_called()
        self.assertEqual(client.requests, [])

    def test_temporary_replacement_restores_after_replacement_upload_fails(
        self,
    ) -> None:
        client = ScriptedClient([])
        replacement_error = FileTransferError("replacement upload failed")
        with (
            patch(
                "tests.hardware.hil_file_transfer.download_file",
                return_value=b"original-log",
            ),
            patch(
                "tests.hardware.hil_file_transfer.upload_file",
                side_effect=[replacement_error, None],
            ) as upload,
            self.assertRaisesRegex(FileTransferError, "replacement upload failed"),
        ):
            with temporary_file_replacement(client, "/sd/serial.log", b""):
                pass

        self.assertEqual(
            upload.call_args_list,
            [
                call(client, "/sd/serial.log", b""),
                call(client, "/sd/serial.log", b"original-log"),
            ],
        )

    def test_temporary_replacement_reports_failed_absence_restore(self) -> None:
        client = ScriptedClient(
            [[ReceivedFrame(OPERATION_FAILURE, b"Could not delete")]]
        )
        with (
            patch(
                "tests.hardware.hil_file_transfer.download_file",
                side_effect=FileTransferError(
                    "Error: failed to open file [/sd/serial.log]!"
                ),
            ),
            patch("tests.hardware.hil_file_transfer.upload_file"),
            self.assertRaisesRegex(FileTransferError, "failed to remove"),
        ):
            with temporary_file_replacement(client, "/sd/serial.log", b""):
                pass

    def test_upload_sends_md5_geometry_and_requested_blocks(self) -> None:
        data = b"abcdef"
        client = ScriptedClient(
            [
                [ReceivedFrame(FILE_GEOMETRY, b"")],
                [ReceivedFrame(FILE_DATA, (1).to_bytes(4, "big"))],
                [ReceivedFrame(FILE_DATA, (2).to_bytes(4, "big"))],
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: upload success")],
            ]
        )

        upload_file(client, "/round.bin", data, block_size=3)

        self.assertEqual(client.requests[0], (FILE_COMMAND, b"upload /round.bin"))
        self.assertEqual(
            client.requests[1],
            (FILE_MD5, hashlib.md5(data).hexdigest().encode("ascii")),
        )
        self.assertEqual(client.requests[2], (FILE_GEOMETRY, (2).to_bytes(4, "big")))
        self.assertEqual(client.requests[3], (FILE_DATA, b"\0\0\0\1abc"))
        self.assertEqual(client.requests[4], (FILE_DATA, b"\0\0\0\2def"))

    def test_upload_accepts_coalesced_completion_and_success(self) -> None:
        """Retains a TCP read containing both final target events."""

        data = b"abc"
        client = ScriptedClient(
            [
                [ReceivedFrame(FILE_GEOMETRY, b"")],
                [ReceivedFrame(FILE_DATA, (1).to_bytes(4, "big"))],
                [
                    ReceivedFrame(FILE_COMPLETE, b"ok\r\n"),
                    ReceivedFrame(FILE_SUCCESS, b"Info: upload success"),
                ],
            ]
        )

        upload_file(client, "/coalesced.bin", data)

        self.assertEqual(client.responses, [])

    def test_download_uses_announced_geometry_and_verifies_md5(self) -> None:
        data = b"abcdef"
        digest = hashlib.md5(data).hexdigest().encode("ascii")
        client = ScriptedClient(
            [
                [ReceivedFrame(FILE_MD5, digest)],
                [ReceivedFrame(FILE_GEOMETRY, b"\0\0\0\2\0\3")],
                [ReceivedFrame(FILE_DATA, b"\0\0\0\1abc")],
                [ReceivedFrame(FILE_DATA, b"\0\0\0\2def")],
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: download success")],
            ]
        )

        self.assertEqual(download_file(client, "/round.bin"), data)
        self.assertEqual(client.requests[0], (FILE_COMMAND, b"download /round.bin"))
        self.assertEqual(client.requests[1], (FILE_GEOMETRY, b""))
        self.assertEqual(client.requests[-1], (FILE_COMPLETE, b""))

    def test_download_accepts_coalesced_completion_and_success(self) -> None:
        """Retains both final target events when TCP returns them together."""

        data = b"abc"
        client = ScriptedClient(
            [
                [ReceivedFrame(FILE_MD5, hashlib.md5(data).hexdigest().encode())],
                [ReceivedFrame(FILE_GEOMETRY, b"\0\0\0\1\0\3")],
                [ReceivedFrame(FILE_DATA, b"\0\0\0\1" + data)],
                [
                    ReceivedFrame(FILE_COMPLETE, b"ok\r\n"),
                    ReceivedFrame(FILE_SUCCESS, b"Info: download success"),
                ],
            ]
        )

        self.assertEqual(download_file(client, "/coalesced.bin"), data)
        self.assertEqual(client.responses, [])

    def test_upload_continues_from_timed_retry_at_known_phase(self) -> None:
        data = b"abc"
        retry = [ReceivedFrame(FILE_RETRY, b"Info: need retry!")]
        client = ScriptedClient(
            [
                retry,
                retry,
                retry,
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: upload success")],
            ]
        )

        upload_file(client, "/retry.bin", data)

        self.assertEqual(
            client.requests.count((FILE_DATA, b"\0\0\0\1abc")), 2
        )

    def test_upload_recovers_missing_geometry_request_without_restarting(self) -> None:
        """Repeats MD5 under HFTU-024 while preserving the admitted upload."""

        data = b"abc"
        client = ScriptedClient(
            [
                [],
                *([[]] * 50),
                [ReceivedFrame(FILE_GEOMETRY, b"")],
                [ReceivedFrame(FILE_DATA, (1).to_bytes(4, "big"))],
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: upload success")],
            ]
        )

        upload_file(client, "/missing-geometry.bin", data)

        self.assertEqual(
            client.requests.count((FILE_COMMAND, b"upload /missing-geometry.bin")),
            1,
        )
        expected_md5 = hashlib.md5(data).hexdigest().encode("ascii")
        self.assertEqual(client.requests.count((FILE_MD5, expected_md5)), 52)

    def test_download_can_skip_md5_for_an_internally_appended_debug_log(self) -> None:
        client = ScriptedClient(
            [
                [ReceivedFrame(FILE_MD5, b"0" * 32)],
                [ReceivedFrame(FILE_GEOMETRY, b"\0\0\0\1\0\3")],
                [ReceivedFrame(FILE_DATA, b"\0\0\0\1log")],
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: download success")],
            ]
        )

        self.assertEqual(
            download_file(client, "/serial.log", verify_md5=False), b"log"
        )

    def test_download_retries_an_omitted_data_response_with_b6(self) -> None:
        """Uses HFTD-008 after TRN-005 omits a pending data response."""

        data = b"retry-data"
        client = ScriptedClient(
            [
                [ReceivedFrame(FILE_MD5, hashlib.md5(data).hexdigest().encode())],
                [ReceivedFrame(FILE_GEOMETRY, b"\0\0\0\1\0\x0a")],
                [],
                [ReceivedFrame(FILE_DATA, b"\0\0\0\1" + data)],
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: download success")],
            ]
        )

        self.assertEqual(download_file(client, "/retry-download.bin"), data)
        self.assertEqual(client.requests[3], (FILE_RETRY, b""))

    def test_download_repeats_an_omitted_initial_md5_with_b1(self) -> None:
        """Uses HFTD-005 after TRN-006 omits the opening MD5 response."""

        data = b"md5-retry"
        client = ScriptedClient(
            [
                [],
                [ReceivedFrame(FILE_MD5, hashlib.md5(data).hexdigest().encode())],
                [ReceivedFrame(FILE_GEOMETRY, b"\0\0\0\1\0\x09")],
                [ReceivedFrame(FILE_DATA, b"\0\0\0\1" + data)],
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: download success")],
            ]
        )

        self.assertEqual(download_file(client, "/md5-retry.bin"), data)
        self.assertEqual(client.requests[1], (FILE_MD5, b""))

    def test_download_repeats_omitted_geometry_with_b2(self) -> None:
        """Uses HFTD-005 after TRN-006 omits the geometry response."""

        data = b"geometry"
        client = ScriptedClient(
            [
                [ReceivedFrame(FILE_MD5, hashlib.md5(data).hexdigest().encode())],
                [],
                [ReceivedFrame(FILE_GEOMETRY, b"\0\0\0\1\0\x08")],
                [ReceivedFrame(FILE_DATA, b"\0\0\0\1" + data)],
                [ReceivedFrame(FILE_COMPLETE, b"ok\r\n")],
                [ReceivedFrame(FILE_SUCCESS, b"Info: download success")],
            ]
        )

        self.assertEqual(download_file(client, "/geometry.bin"), data)
        self.assertEqual(client.requests[2], (FILE_GEOMETRY, b""))


if __name__ == "__main__":
    unittest.main()
