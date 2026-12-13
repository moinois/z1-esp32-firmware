"""Tests for the authoritative firmware version configuration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.firmware_version import FirmwareVersion, load_firmware_version


class FirmwareVersionTests(unittest.TestCase):
    def test_repository_configuration_has_the_expected_identity(self) -> None:
        root = Path(__file__).resolve().parents[2]

        version = load_firmware_version(root / "firmware-version.conf")

        self.assertEqual(version, FirmwareVersion(0, 1, 13, True))
        self.assertEqual(version.encoded, 0x0000010D)
        self.assertEqual(version.encoded_hex, "0x0000010D")
        self.assertEqual(version.text, "0.1.13")
        self.assertEqual(version.reported_text(), "0.1.13c")
        self.assertEqual(version.reported_text(False), "0.1.13")

    def test_rejects_unknown_duplicate_and_missing_keys(self) -> None:
        cases = (
            ("VERSION_UNKNOWN=1\n", "unknown"),
            ("VERSION_MAJOR=0\nVERSION_MAJOR=1\n", "duplicate"),
            ("VERSION_MAJOR=0\n", "missing"),
        )
        for content, message in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "version.conf"
                path.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    load_firmware_version(path)

    def test_rejects_invalid_component_and_community_values(self) -> None:
        template = (
            "VERSION_MAJOR={major}\n"
            "VERSION_MINOR=1\n"
            "VERSION_REVISION=13\n"
            "VERSION_COMMUNITY={community}\n"
        )
        cases = (("01", "true", "decimal"), ("256", "true", "one byte"), ("0", "yes", "true or false"))
        for major, community, message in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "version.conf"
                path.write_text(
                    template.format(major=major, community=community),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(ValueError, message):
                    load_firmware_version(path)


if __name__ == "__main__":
    unittest.main()
