"""Tests for the independent Web UI SemVer source."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.webui_version import WebUiVersion, load_webui_version, write_webui_version


class WebUiVersionTests(unittest.TestCase):
    def test_project_version_is_valid_numeric_semver(self) -> None:
        version = load_webui_version()
        self.assertRegex(version.text, r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
        self.assertEqual(version.tag, f"v{version.text}")

    def test_bumps_follow_semver_component_reset_rules(self) -> None:
        version = WebUiVersion(2, 3, 4)
        self.assertEqual(version.bump("patch"), WebUiVersion(2, 3, 5))
        self.assertEqual(version.bump("minor"), WebUiVersion(2, 4, 0))
        self.assertEqual(version.bump("major"), WebUiVersion(3, 0, 0))

    def test_loader_rejects_leading_v_and_extra_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "version.json"
            path.write_text('{"version":"v1.2.3"}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "without a leading v"):
                load_webui_version(path)
            path.write_text(
                '{"version":"1.2.3","other":true}\n', encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "only a version field"):
                load_webui_version(path)

    def test_writer_keeps_the_shipped_json_shape(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "version.json"
            write_webui_version(path, WebUiVersion(1, 2, 3))
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")), {"version": "1.2.3"}
            )


if __name__ == "__main__":
    unittest.main()
