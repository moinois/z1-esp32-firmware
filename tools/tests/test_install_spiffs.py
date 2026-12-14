"""Tests the SPIFFS installer checks without touching a target device."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.install_spiffs import (
    InstallerError,
    PartitionInfo,
    _validate_local_image,
    parse_partition_info,
)


class InstallSpiffsTests(unittest.TestCase):
    """Protects the fail-closed checks that run before any target erase."""

    def test_parses_parttool_partition_description(self) -> None:
        self.assertEqual(
            parse_partition_info(
                "spiffs 1 130 0x340000 0xb0000 False False"
            ),
            PartitionInfo(
                name="spiffs",
                type="1",
                subtype="130",
                offset=0x340000,
                size=0xB0000,
                encrypted=False,
                readonly=False,
            ),
        )

    def test_rejects_an_image_that_is_not_the_complete_partition(self) -> None:
        expected = PartitionInfo(
            name="spiffs",
            type="1",
            subtype="130",
            offset=0x340000,
            size=16,
            encrypted=False,
            readonly=False,
        )
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "spiffs.bin"
            image.write_bytes(b"too short")
            with self.assertRaisesRegex(InstallerError, "refusing a partial image"):
                _validate_local_image(image, expected)

    def test_rejects_encrypted_or_readonly_spiffs_partitions(self) -> None:
        expected = PartitionInfo(
            name="spiffs",
            type="1",
            subtype="130",
            offset=0x340000,
            size=4,
            encrypted=True,
            readonly=False,
        )
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "spiffs.bin"
            image.write_bytes(b"1234")
            with self.assertRaisesRegex(InstallerError, "encrypted or read-only"):
                _validate_local_image(image, expected)


if __name__ == "__main__":
    unittest.main()
