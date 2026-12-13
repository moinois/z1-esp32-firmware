"""Tests safe loading of the local hardware-test configuration."""

from __future__ import annotations

import ast
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from tests.hardware.hil_config import (
    CONFIGURABLE_KEYS,
    expected_firmware_version_text,
    load_hil_environment,
    native_usb_fixture_enabled,
    parse_hil_config,
    resolve_target_ipv4,
)


class HilConfigTests(unittest.TestCase):
    """Verifies parsing, overrides, and persistent safety boundaries."""

    def _write(self, content: str) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "hil-config.env"
        path.write_text(content, encoding="utf-8")
        return path

    def test_loads_supported_values_without_shell_expansion(self) -> None:
        path = self._write(
            "Z1_HIL_HOST=z1-test.local\n"
            "Z1_HIL_WIFI_OBSERVER_HOST=z1-observer.local\n"
            'Z1_HIL_WIFI_SSID="test network"\n'
            'Z1_HIL_WIFI_PASSWORD="$(not-executed)"\n'
        )
        environment: dict[str, str] = {}

        result = load_hil_environment(path, environment=environment)

        self.assertTrue(result.found)
        self.assertEqual(environment["Z1_HIL_HOST"], "z1-test.local")
        self.assertEqual(
            environment["Z1_HIL_WIFI_OBSERVER_HOST"], "z1-observer.local"
        )
        self.assertEqual(environment["Z1_HIL_WIFI_SSID"], "test network")
        self.assertEqual(environment["Z1_HIL_WIFI_PASSWORD"], "$(not-executed)")

    def test_process_environment_overrides_file(self) -> None:
        path = self._write("Z1_HIL_TRANSPORT=tcp\nZ1_HIL_SD=1\n")
        environment = {"Z1_HIL_TRANSPORT": "usb"}

        result = load_hil_environment(path, environment=environment)

        self.assertEqual(environment["Z1_HIL_TRANSPORT"], "usb")
        self.assertEqual(environment["Z1_HIL_SD"], "1")
        self.assertEqual(result.loaded_keys, ("Z1_HIL_SD",))
        self.assertEqual(result.overridden_keys, ("Z1_HIL_TRANSPORT",))

    def test_expected_firmware_version_uses_selected_profile(self) -> None:
        self.assertEqual(
            expected_firmware_version_text({"Z1_HIL_COMMUNITY_VERSION": "1"}),
            "0.1.13c",
        )
        self.assertEqual(
            expected_firmware_version_text({"Z1_HIL_COMMUNITY_VERSION": "0"}),
            "0.1.13",
        )
        with self.assertRaisesRegex(ValueError, "must be 0 or 1"):
            expected_firmware_version_text({"Z1_HIL_COMMUNITY_VERSION": "yes"})

    def test_explicit_network_target_requires_matching_usb_declaration(self) -> None:
        self.assertFalse(native_usb_fixture_enabled({"Z1_HIL_HOST": "cnc.away"}))
        self.assertFalse(
            native_usb_fixture_enabled(
                {"Z1_HIL_HOST": "cnc.away", "Z1_HIL_USB": "0"}
            )
        )
        self.assertTrue(
            native_usb_fixture_enabled(
                {"Z1_HIL_HOST": "cnc.away", "Z1_HIL_USB": "1"}
            )
        )
        self.assertTrue(native_usb_fixture_enabled({"Z1_HIL_TRANSPORT": "usb"}))
        with self.assertRaisesRegex(ValueError, "must be 0 or 1"):
            native_usb_fixture_enabled({"Z1_HIL_USB": "yes"})

    def test_target_address_is_resolved_once_for_a_stable_hil_session(self) -> None:
        self.assertEqual(resolve_target_ipv4("192.0.2.19"), "192.0.2.19")
        with patch(
            "tests.hardware.hil_config.socket.gethostbyname",
            return_value="192.0.2.20",
        ) as resolver:
            self.assertEqual(resolve_target_ipv4("z1-test.local"), "192.0.2.20")
            resolver.assert_called_once_with("z1-test.local")

    def test_target_resolution_error_is_actionable(self) -> None:
        with patch(
            "tests.hardware.hil_config.socket.gethostbyname",
            side_effect=socket.gaierror("lookup unavailable"),
        ):
            with self.assertRaisesRegex(ValueError, "cannot resolve HIL target"):
                resolve_target_ipv4("z1-test.local")

    def test_missing_default_is_not_an_error(self) -> None:
        path = Path("/definitely/missing/z1-hil-config.env")
        with patch("tests.hardware.hil_config.DEFAULT_HIL_CONFIG", path):
            result = load_hil_environment(environment={})
        self.assertFalse(result.found)
        self.assertEqual(result.loaded_keys, ())

    def test_missing_explicit_file_is_an_error(self) -> None:
        environment = {"Z1_HIL_CONFIG": "/definitely/missing/z1-hil-config.env"}
        with self.assertRaisesRegex(FileNotFoundError, "does not exist"):
            load_hil_environment(environment=environment)

    def test_rejects_persisted_safety_permission(self) -> None:
        path = self._write("Z1_ALLOW_DESTRUCTIVE=1\n")
        with self.assertRaisesRegex(ValueError, "per-run safety permission"):
            parse_hil_config(path)

    def test_rejects_unknown_and_duplicate_settings(self) -> None:
        unknown = self._write("Z1_HIL_UNKNOWN=1\n")
        with self.assertRaisesRegex(ValueError, "unsupported HIL setting"):
            parse_hil_config(unknown)

        duplicate = self._write("Z1_HIL_SD=1\nZ1_HIL_SD=0\n")
        with self.assertRaisesRegex(ValueError, "duplicate HIL setting"):
            parse_hil_config(duplicate)

    def test_every_hardware_environment_read_is_supported_and_templated(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        discovered: set[str] = set()
        for path in (repository / "tests" / "hardware").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                if not isinstance(node.func, ast.Attribute):
                    continue
                if not (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "os"
                    and node.func.attr == "getenv"
                ):
                    continue
                key = node.args[0]
                if isinstance(key, ast.Constant) and str(key.value).startswith(
                    "Z1_HIL_"
                ):
                    discovered.add(str(key.value))

        self.assertEqual(discovered - CONFIGURABLE_KEYS, set())
        template = (repository / "hil-config.example.env").read_text(
            encoding="utf-8"
        )
        self.assertEqual(
            {key for key in CONFIGURABLE_KEYS if key not in template}, set()
        )


if __name__ == "__main__":
    unittest.main()
