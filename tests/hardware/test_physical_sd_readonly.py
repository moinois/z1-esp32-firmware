"""Read-only checks against the SD card physically installed in a Makera Z1."""

from __future__ import annotations

import hashlib
import re

import pytest

from tests.hardware.hil_file_transfer import download_file
from tests.hardware.hil_protocol import GENERAL_COMMAND, TcpProtocolClient


_SAFE_CONFIG_KEYS = (
    "SD_OK",
    "POWER.AUTO_SLEEP",
    "DEFAULT_SEEK_RATE",
    "ACCELERATION",
    "new_status_format",
    "default_seek_rate",
    "junction_deviation",
    "acceleration",
)


def _config_value(content: bytes, selected_key: str) -> str | None:
    """Extracts one non-secret controller setting using CFG-002/CFG-003 rules."""

    for raw_line in content.decode("utf-8", errors="strict").splitlines():
        if not raw_line or raw_line[0] in ";\r\n":
            continue
        separator = raw_line.find("=")
        space_separator = False
        if separator < 0:
            separator = raw_line.find(" ")
            space_separator = True
        if separator < 0:
            continue
        key = raw_line[:separator][:63].rstrip(" \t")
        if key != selected_key:
            continue
        value = raw_line[separator + 1 :]
        value = value.lstrip(" " if space_separator else " \t")
        value = value.split("#", 1)[0]
        while len(value) >= 2 and value[-1] in " \t\r\n\f\v":
            value = value[:-1]
        return value[:255]
    return None


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.sd
@pytest.mark.requirement("SD-001")
@pytest.mark.requirement("CFG-001")
@pytest.mark.requirement("CFG-002")
@pytest.mark.requirement("CFG-003")
@pytest.mark.requirement("CFG-010")
@pytest.mark.requirement("CFG-012")
@pytest.mark.requirement("CFG-015")
@pytest.mark.requirement("CFG-016")
@pytest.mark.requirement("HFTD-001")
@pytest.mark.requirement("FILE-027")
@pytest.mark.requirement("FILE-029")
def test_physical_config_is_listed_and_downloads_with_valid_md5(
    sd_client, physical_sd_fixture, hil_evidence
) -> None:
    """Cross-checks every read while preserving the installed configuration."""

    # The specification addresses the installed card through its explicit
    # `/sd` VFS path; generic HFT-004 normalization is host-tested separately.
    listing = sd_client.exchange(GENERAL_COMMAND, b"ls /sd", 5.0)
    combined = b"\n".join(frame.payload for frame in listing)
    assert b"config.txt" in combined.lower(), combined

    before = download_file(sd_client, "/sd/config.txt", timeout_seconds=8.0)
    assert before.startswith(b"### Carvera settings")
    digest = hashlib.md5(before).hexdigest()

    md5_frames = sd_client.exchange(
        GENERAL_COMMAND, b"md5sum /sd/config.txt", timeout_seconds=5.0
    )
    md5_matches = [
        match
        for frame in md5_frames
        if frame.frame_type == 0x90
        for match in [re.fullmatch(
            rb"([0-9a-fA-F]{32})/sd/config\.txt\r\n", frame.payload
        )]
        if match is not None
    ]
    assert len(md5_matches) == 1, md5_frames
    md5_match = md5_matches[0]
    assert md5_match.group(1).decode("ascii").lower() == digest

    selected_key = next(
        (key for key in _SAFE_CONFIG_KEYS if _config_value(before, key) is not None),
        None,
    )
    assert selected_key is not None, "no allowlisted non-secret setting in config.txt"
    expected_value = _config_value(before, selected_key)
    config_frames = sd_client.exchange(
        GENERAL_COMMAND,
        f"config-get sd {selected_key}".encode("ascii"),
        timeout_seconds=5.0,
    )
    expected_response = (
        f"sd: {selected_key} is set to {expected_value}\r\n".encode("utf-8")
    )
    assert any(
        frame.frame_type == 0x90 and frame.payload == expected_response
        for frame in config_frames
    ), config_frames

    after = download_file(sd_client, "/sd/config.txt", timeout_seconds=8.0)
    assert after == before
    hil_evidence({
        "operation": "physical-config-read-invariance",
        "bytes": len(before),
        "md5": digest,
        "sha256": hashlib.sha256(before).hexdigest(),
        "queried_key": selected_key,
        "unchanged": True,
    })


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.sd
@pytest.mark.tcp
@pytest.mark.usb
@pytest.mark.requirement("HFTD-001")
def test_physical_config_is_identical_over_usb_and_tcp(
    usb_client, tcp_host: str, physical_sd_fixture
) -> None:
    """Compares both production transport paths without modifying the card."""

    usb_content = download_file(usb_client, "/sd/config.txt", timeout_seconds=8.0)
    tcp_content = download_file(
        TcpProtocolClient(tcp_host), "/sd/config.txt", timeout_seconds=8.0
    )
    assert tcp_content == usb_content
