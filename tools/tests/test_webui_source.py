"""Validates the repository Web UI structure without a browser runtime."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class _Document(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.elements: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(
        self, tag: str, attributes: list[tuple[str, str | None]]
    ) -> None:
        self.elements.append((tag, dict(attributes)))

    def with_attribute(self, name: str, value: str) -> list[dict[str, str | None]]:
        return [attributes for _, attributes in self.elements if attributes.get(name) == value]


class WebUiSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = (ROOT / "webui" / "index.html").read_text(encoding="utf-8")
        cls.javascript = (ROOT / "webui" / "app.js").read_text(encoding="utf-8")
        cls.document = _Document()
        cls.document.feed(cls.html)
        cls.document.close()

    def test_settings_and_update_tabs_have_linked_panels(self) -> None:
        settings_tab = self.document.with_attribute("id", "settings-tab")[0]
        updates_tab = self.document.with_attribute("id", "updates-tab")[0]
        self.assertEqual(settings_tab["aria-controls"], "settings-panel")
        self.assertEqual(settings_tab["aria-selected"], "true")
        self.assertEqual(updates_tab["aria-controls"], "updates-panel")
        self.assertEqual(updates_tab["aria-selected"], "false")
        self.assertTrue(self.document.with_attribute("id", "settings-panel"))
        self.assertTrue(self.document.with_attribute("id", "updates-panel"))
        self.assertIn("selectTab", self.javascript)

    def test_configuration_fields_match_persisted_parser_limits(self) -> None:
        key = self.document.with_attribute("class", "key")[0]
        value = self.document.with_attribute("class", "value")[0]
        self.assertEqual(key["maxlength"], "63")
        self.assertEqual(value["maxlength"], "255")
        self.assertIn("/sd/config.txt", self.html)
        self.assertNotIn("MAINBOARD_", self.html + self.javascript)

    def test_both_binary_update_endpoints_are_explicit(self) -> None:
        endpoints = {
            attributes.get("data-endpoint"): attributes.get("data-field")
            for _, attributes in self.document.elements
            if attributes.get("class") == "update-card"
        }
        self.assertEqual(endpoints, {"/update": "firmware", "/updateffs": "spiffs"})
        self.assertIn("XMLHttpRequest", self.javascript)
        self.assertIn("window.confirm", self.javascript)


if __name__ == "__main__":
    unittest.main()
