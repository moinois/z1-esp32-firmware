"""Latched block-device fault injection for the PSRAM-backed mock SD."""

from __future__ import annotations

import os

import pytest

from tests.hardware.hil_file_transfer import (
    FILE_CANCEL,
    FileTransferError,
    download_file,
    upload_file,
)
from tests.hardware.hil_protocol import GENERAL_COMMAND, TcpProtocolClient


def _payload(frames) -> bytes:
    """Joins framed text independently of transport chunking."""

    return b"\n".join(frame.payload for frame in frames)


def _control(client, action: str) -> bytes:
    """Applies one mock-SD action and returns its exact text response."""

    frames = client.exchange(
        GENERAL_COMMAND, f"mock-sd {action}".encode("ascii"), 5.0
    )
    response = next(
        (frame.payload for frame in frames if frame.payload.startswith(b"mock-sd ")),
        None,
    )
    return response if response is not None else _payload(frames)


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.sd
@pytest.mark.tcp
@pytest.mark.requirement("SD-001")
@pytest.mark.requirement("FILE-010")
@pytest.mark.requirement("FILE-015")
def test_mock_sd_unmount_reports_absence_and_remount_recovers(
    protocol_client, tcp_host: str, sd_fixture
) -> None:
    """Unmounts the VFS, rejects access, and recreates a fresh usable volume."""

    if os.getenv("Z1_HIL_MOCK_SD") != "1":
        pytest.skip("mock SD not declared with Z1_HIL_MOCK_SD=1")
    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    tcp = TcpProtocolClient(tcp_host)
    try:
        assert _control(protocol_client, "unmount") == b"mock-sd unmounted\n"
        assert _control(tcp, "status") == b"mock-sd unmounted\n"
        # DirectoryListing retains the specified completion frame on open
        # failure; the target adapter now rejects before falling through to a
        # host-directory VFS path and records ENODEV in APP_FILE diagnostics.
        listed = _payload(tcp.exchange(GENERAL_COMMAND, b"ls /sd", 5.0))
        assert listed == b"Load directory finished.\r\n"
        with pytest.raises(FileTransferError, match="failed to open file"):
            upload_file(protocol_client, "/sd/ABSENT.BIN", b"must-not-write")

        assert _control(tcp, "mount") == b"mock-sd mounted\n"
        upload_file(protocol_client, "/sd/RECOVER.BIN", b"mounted-again")
        assert download_file(protocol_client, "/sd/RECOVER.BIN") == b"mounted-again"
    finally:
        _control(protocol_client, "clear")
        if _control(protocol_client, "status") == b"mock-sd unmounted\n":
            _control(protocol_client, "mount")
        try:
            protocol_client.exchange(GENERAL_COMMAND, b"rm /sd/RECOVER.BIN", 4.0)
        except Exception:
            pass


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.sd
@pytest.mark.requirement("SD-002")
@pytest.mark.requirement("HFTU-008")
@pytest.mark.requirement("HFTD-005")
def test_mock_sd_latched_read_write_and_sync_faults_recover(
    protocol_client, sd_fixture
) -> None:
    """Forces each disk callback to fail until cleared, then proves reuse."""

    if os.getenv("Z1_HIL_MOCK_SD") != "1":
        pytest.skip("mock SD not declared with Z1_HIL_MOCK_SD=1")
    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    content = bytes((index * 17 + 5) & 0xFF for index in range(16 * 1024))
    try:
        upload_file(protocol_client, "/sd/READ.BIN", content)
        assert _control(protocol_client, "fail-read") == b"mock-sd fail-read armed\n"
        with pytest.raises(FileTransferError):
            download_file(protocol_client, "/sd/READ.BIN")
        assert _control(protocol_client, "clear") == b"mock-sd faults cleared\n"
        assert download_file(protocol_client, "/sd/READ.BIN") == content

        assert _control(protocol_client, "fail-write") == b"mock-sd fail-write armed\n"
        with pytest.raises(FileTransferError):
            upload_file(protocol_client, "/sd/WRITE.BIN", b"write-must-fail")
        try:
            protocol_client.exchange(FILE_CANCEL, b"", 2.0)
        except Exception:
            pass
        _control(protocol_client, "clear")
        # Reformat after a deliberately failed FAT metadata update, then prove
        # that ownership, callbacks, and the VFS all recover together.
        _control(protocol_client, "unmount")
        assert _control(protocol_client, "mount") == b"mock-sd mounted\n"
        upload_file(protocol_client, "/sd/WRITE.BIN", b"write-recovered")
        assert download_file(protocol_client, "/sd/WRITE.BIN") == b"write-recovered"

        assert _control(protocol_client, "fail-sync") == b"mock-sd fail-sync armed\n"
        failed = _payload(
            protocol_client.exchange(GENERAL_COMMAND, b"mkdir /sd/SYNCFAIL", 5.0)
        ).lower()
        assert b"created directory" not in failed
        _control(protocol_client, "clear")
        recovered = _payload(
            protocol_client.exchange(GENERAL_COMMAND, b"mkdir /sd/SYNCOK", 5.0)
        ).lower()
        assert b"created directory" in recovered
    finally:
        try:
            protocol_client.exchange(FILE_CANCEL, b"", 2.0)
        except Exception:
            pass
        _control(protocol_client, "clear")
        if _control(protocol_client, "status") == b"mock-sd unmounted\n":
            _control(protocol_client, "mount")
        for path in ("/sd/READ.BIN", "/sd/WRITE.BIN", "/sd/SYNCFAIL", "/sd/SYNCOK"):
            try:
                protocol_client.exchange(
                    GENERAL_COMMAND, f"rm -R {path}".encode("ascii"), 4.0
                )
            except Exception:
                pass
