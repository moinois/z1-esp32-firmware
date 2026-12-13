"""Validates the repository Web UI structure without a browser runtime."""

from __future__ import annotations

from html.parser import HTMLParser
import json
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
        cls.schema = json.loads(
            (ROOT / "webui" / "settings-schema.json").read_text(encoding="utf-8")
        )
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
        self.assertEqual(key["maxlength"], "63")
        self.assertIn("control.maxLength = 255", self.javascript)
        self.assertIn("/sd/config.txt", self.html)
        self.assertNotIn("MAINBOARD_", self.html + self.javascript)

    def test_settings_use_one_grouped_two_column_table(self) -> None:
        table = self.document.with_attribute("class", "settings-table")[0]
        body = self.document.with_attribute("id", "settings")[0]
        self.assertEqual(table.get("class"), "settings-table")
        self.assertEqual(body.get("aria-live"), "polite")
        self.assertIn('<th scope="col">Setting</th>', self.html)
        self.assertIn('<th scope="col">Value</th>', self.html)
        self.assertNotIn(">Key<", self.html)
        self.assertIn("Camera Settings", self.javascript)
        self.assertIn("Machine Settings", self.javascript)
        self.assertIn("Video stream and time-lapse recording.", self.javascript)
        self.assertNotIn("Mainboard Settings", self.javascript)
        self.assertNotIn("Controller Settings", self.javascript)
        self.assertNotIn("CNC Settings", self.javascript)
        self.assertNotIn("ESP32-local", self.javascript)
        self.assertNotIn("motion controller", self.javascript)
        self.assertIn("setting.key.startsWith('*')", self.javascript)
        self.assertIn("localeCompare", self.javascript)

    def test_settings_schema_defines_user_labels_types_and_constraints(self) -> None:
        self.assertEqual(self.schema["version"], 1)
        self.assertEqual(len(self.schema["settings"]), 81)
        allowed_types = {"boolean", "integer", "float", "string"}
        internal_terms = {"mainboard", "controller", "esp32-local", "motion controller"}
        for name, group in self.schema["groups"].items():
            with self.subTest(group=name):
                user_text = f'{group["label"]} {group["description"]}'.lower()
                for term in internal_terms:
                    self.assertNotIn(term, user_text)
        for key, definition in self.schema["settings"].items():
            with self.subTest(key=key):
                self.assertIn(definition["type"], allowed_types)
                self.assertTrue(definition["label"])
                self.assertTrue(definition["description"])
                self.assertIn(definition["group"], self.schema["groups"])
                user_text = " ".join(
                    [
                        definition["label"],
                        definition["description"],
                        *(option["label"] for option in definition.get("options", [])),
                    ]
                ).lower()
                for term in internal_terms:
                    self.assertNotIn(term, user_text)
                if "min" in definition and "max" in definition:
                    self.assertLessEqual(definition["min"], definition["max"])
                for option in definition.get("options", []):
                    self.assertIn("value", option)
                    self.assertTrue(option["label"])

        recording = self.schema["settings"]["*MAINBOARD.VIDEO_REC_FRAMESIZE"]
        self.assertEqual(recording["type"], "integer")
        self.assertIn(
            {"value": "14", "label": "1280 × 1024"}, recording["options"]
        )
        interval = self.schema["settings"]["*MAINBOARD.TIME_INTERVAL_FRAMES"]
        self.assertEqual((interval["min"], interval["max"]), (1000, 2147483647))
        long_press = self.schema["settings"]["MAIN_BUTTON_LONG_PRESS_ENABLE"]
        self.assertEqual(
            {option["value"] for option in long_press["options"]},
            {"None", "Repeat", "Sleep", "ToolChange"},
        )
        self.assertEqual(long_press["label"], "Pressing the front main button will")
        self.assertEqual(
            long_press["options"][-1]["label"], "initiate a tool change"
        )

    def test_schema_drives_selects_and_numeric_input_validation(self) -> None:
        self.assertIn("/settings-schema.json", self.javascript)
        self.assertIn("definition?.options ? 'select' : 'input'", self.javascript)
        self.assertIn("control.min = String(definition.min)", self.javascript)
        self.assertIn("control.max = String(definition.max)", self.javascript)
        self.assertIn("control.step = String(definition.step", self.javascript)
        self.assertIn("definition?.label ?? setting.key", self.javascript)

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
