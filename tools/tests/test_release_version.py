"""Tests for the firmware release version convention."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.firmware_version import FirmwareVersion, load_firmware_version
from tools.release_version import parse_release_version, validate_against_configured


class ReleaseVersionTests(unittest.TestCase):
    def test_accepts_community_marker_before_prerelease(self) -> None:
        version = parse_release_version("0.1.13c-beta.1")

        self.assertEqual(version.numeric_text, "0.1.13")
        self.assertTrue(version.community)
        self.assertEqual(version.prerelease, "-beta.1")
        self.assertIsNone(version.build)
        self.assertEqual(version.encoded, 0x0000010D)

    def test_accepts_standard_and_build_metadata_forms(self) -> None:
        standard = parse_release_version("1.2.3-rc.1")
        community = parse_release_version("1.2.3c+build.7")

        self.assertFalse(standard.community)
        self.assertEqual(standard.prerelease, "-rc.1")
        self.assertTrue(community.community)
        self.assertEqual(community.build, "+build.7")

    def test_rejects_invalid_community_marker_and_semver(self) -> None:
        for value in (
            "0.1.13C-beta.1",
            "0.1.13cc-beta.1",
            "01.1.13c-beta.1",
            "0.1.13c-beta..1",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_release_version(value)

    def test_release_must_match_configured_identity_and_profile(self) -> None:
        configured = FirmwareVersion(0, 1, 13, True)
        validate_against_configured(
            parse_release_version("0.1.13c-beta.1"), configured
        )

        with self.assertRaisesRegex(ValueError, "community marker"):
            validate_against_configured(
                parse_release_version("0.1.13-beta.1"), configured
            )
        with self.assertRaisesRegex(ValueError, "numeric version"):
            validate_against_configured(
                parse_release_version("0.1.12c-beta.1"), configured
            )

    def test_cli_style_configuration_is_the_repository_source(self) -> None:
        root = Path(__file__).resolve().parents[2]
        configured = load_firmware_version(root / "firmware-version.conf")
        validate_against_configured(
            parse_release_version("0.1.13c-beta.1"), configured
        )

    def test_non_community_configuration_rejects_marker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "firmware-version.conf"
            path.write_text(
                "VERSION_MAJOR=1\n"
                "VERSION_MINOR=2\n"
                "VERSION_REVISION=3\n"
                "VERSION_COMMUNITY=false\n",
                encoding="utf-8",
            )
            configured = load_firmware_version(path)

        validate_against_configured(
            parse_release_version("1.2.3-beta.1"), configured
        )
        with self.assertRaisesRegex(ValueError, "community marker"):
            validate_against_configured(
                parse_release_version("1.2.3c-beta.1"), configured
            )


if __name__ == "__main__":
    unittest.main()
