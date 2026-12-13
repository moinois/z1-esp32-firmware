"""Tests aggregate-install post-reboot transport recovery."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from tests.hardware import test_ota
from tests.hardware.hil_file_transfer import FileTransferError


def test_absence_check_reconnects_after_post_reboot_reset(monkeypatch) -> None:
    first = MagicMock()
    second = MagicMock()
    client_type = MagicMock(side_effect=[first, second])
    missing = FileTransferError(
        "Error: failed to open file [/sd/firmware.bin]!"
    )

    monkeypatch.setattr(test_ota, "TcpProtocolClient", client_type)
    monkeypatch.setattr(
        test_ota,
        "download_file",
        MagicMock(side_effect=[ConnectionResetError(), missing]),
    )
    monkeypatch.setattr(test_ota.time, "sleep", lambda _: None)

    test_ota._wait_for_absent_update_package(
        "target", timeout_seconds=1.0, poll_interval_seconds=0.0
    )

    assert client_type.call_count == 2
    first.close.assert_called_once_with()
    second.close.assert_called_once_with()


def test_absence_check_does_not_retry_present_package(monkeypatch) -> None:
    client = MagicMock()
    client_type = MagicMock(return_value=client)

    monkeypatch.setattr(test_ota, "TcpProtocolClient", client_type)
    monkeypatch.setattr(test_ota, "download_file", MagicMock(return_value=b"package"))

    with pytest.raises(pytest.fail.Exception, match="refusing to overwrite existing"):
        test_ota._wait_for_absent_update_package("target", timeout_seconds=1.0)

    client_type.assert_called_once_with("target")
    client.close.assert_called_once_with()


def test_absence_check_does_not_retry_unexpected_target_error(monkeypatch) -> None:
    client = MagicMock()
    client_type = MagicMock(return_value=client)

    monkeypatch.setattr(test_ota, "TcpProtocolClient", client_type)
    monkeypatch.setattr(
        test_ota,
        "download_file",
        MagicMock(side_effect=FileTransferError("target permission failure")),
    )

    with pytest.raises(AssertionError):
        test_ota._wait_for_absent_update_package("target", timeout_seconds=1.0)

    client_type.assert_called_once_with("target")
    client.close.assert_called_once_with()
