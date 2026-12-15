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
        cls.css = (ROOT / "webui" / "app.css").read_text(encoding="utf-8")
        cls.javascript = (ROOT / "webui" / "app.js").read_text(encoding="utf-8")
        cls.version = json.loads(
            (ROOT / "webui" / "version.json").read_text(encoding="utf-8")
        )
        cls.schema = json.loads(
            (ROOT / "webui" / "settings-schema.json").read_text(encoding="utf-8")
        )
        cls.document = _Document()
        cls.document.feed(cls.html)
        cls.document.close()

    def test_control_settings_and_update_tabs_have_linked_panels(self) -> None:
        control_tab = self.document.with_attribute("id", "control-tab")[0]
        video_tab = self.document.with_attribute("id", "video-tab")[0]
        settings_tab = self.document.with_attribute("id", "settings-tab")[0]
        updates_tab = self.document.with_attribute("id", "updates-tab")[0]
        diagnostics_tab = self.document.with_attribute("id", "diagnostics-tab")[0]
        self.assertEqual(control_tab["aria-controls"], "control-panel")
        self.assertEqual(control_tab["aria-selected"], "true")
        self.assertEqual(video_tab["aria-controls"], "video-panel")
        self.assertEqual(video_tab["aria-selected"], "false")
        self.assertEqual(settings_tab["aria-controls"], "settings-panel")
        self.assertEqual(settings_tab["aria-selected"], "false")
        self.assertEqual(updates_tab["aria-controls"], "updates-panel")
        self.assertEqual(updates_tab["aria-selected"], "false")
        self.assertEqual(diagnostics_tab["aria-controls"], "diagnostics-panel")
        self.assertEqual(diagnostics_tab["aria-selected"], "false")
        self.assertTrue(self.document.with_attribute("id", "control-panel"))
        self.assertTrue(self.document.with_attribute("id", "video-panel"))
        self.assertTrue(self.document.with_attribute("id", "settings-panel"))
        self.assertTrue(self.document.with_attribute("id", "updates-panel"))
        self.assertTrue(self.document.with_attribute("id", "diagnostics-panel"))
        self.assertRegex(
            self.html, r'id="updates-tab"[^>]*>Maintenance</button>'
        )
        tab_ids = [
            'id="control-tab"',
            'id="video-tab"',
            'id="settings-tab"',
            'id="diagnostics-tab"',
            'id="updates-tab"',
        ]
        self.assertEqual(
            [self.html.index(tab_id) for tab_id in tab_ids],
            sorted(self.html.index(tab_id) for tab_id in tab_ids),
        )
        self.assertIn("selectTab", self.javascript)

    def test_diagnostics_tab_uses_two_user_facing_tables_and_live_status(self) -> None:
        self.assertRegex(
            self.html, r'id="diagnostics-tab"[^>]*>Diagnostics</button>'
        )
        self.assertIn("<h3>Communication MCU</h3>", self.html)
        self.assertIn("<h3>Motion MCU</h3>", self.html)
        self.assertIn("<h3>Temperatures</h3>", self.html)
        self.assertIn('id="diagnostic-power-temperature"', self.html)
        self.assertIn('id="diagnostic-spindle-temperature"', self.html)
        self.assertIn("Core 0", self.html)
        self.assertIn("Core 1", self.html)
        self.assertIn("<th scope=\"row\">Core</th>", self.html)
        self.assertIn("Motion Queue", self.html)
        self.assertIn("Not Implemented", self.html)
        self.assertNotIn("Communication CORE", self.html)
        self.assertNotIn("ESP32-S3", self.html)
        self.assertNotIn("MOTION MCU", self.html)
        self.assertIn("diagnostics-grid", self.html)
        self.assertIn("diagnostics: '/api/diagnostics'", self.javascript)
        self.assertIn("async function loadDiagnostics()", self.javascript)
        self.assertIn("diagnosticsTab.getAttribute('aria-selected') !== 'true'", self.javascript)
        self.assertIn("window.setInterval(loadDiagnostics, 1000)", self.javascript)
        self.assertIn("communication_core_0_busy_percent", self.javascript)
        self.assertIn("power_temperature_c", self.javascript)
        self.assertIn("spindle_temperature_c", self.javascript)
        self.assertIn("'Online'", self.javascript)
        self.assertIn("'Offline'", self.javascript)
        self.assertIn("${Math.max(0, Math.round(numericStatusAge))} ms", self.javascript)
        self.assertNotIn("motion_unavailable_reason", self.javascript)
        self.assertIn(".diagnostics-grid", self.css)
        self.assertIn(".diagnostics-table", self.css)

    def test_video_tab_attaches_on_selection_and_supports_fullscreen(self) -> None:
        self.assertFalse(self.document.with_attribute("id", "video-attach"))
        fullscreen = self.document.with_attribute("id", "video-fullscreen")[0]
        self.assertIn("disabled", fullscreen)
        self.assertTrue(self.document.with_attribute("id", "video-frame"))
        self.assertIn("start_stream", self.javascript)
        self.assertIn("stop_stream", self.javascript)
        self.assertIn(":82/ws_video", self.javascript)
        self.assertIn("videoTab.getAttribute('aria-selected') !== 'true'", self.javascript)
        self.assertIn("if (selected === videoTab) attachVideoStream();", self.javascript)
        self.assertIn("The live camera attaches automatically", self.html)
        self.assertIn("detachVideoStream('Camera detached when leaving the Video tab')", self.javascript)
        self.assertIn("requestFullscreen()", self.javascript)
        self.assertIn("document.exitFullscreen()", self.javascript)
        self.assertIn("fullscreenchange", self.javascript)
        self.assertIn("video-stage.is-fullscreen", self.css)
        self.assertIn(".video-frame[hidden]", self.css)

    def test_control_panel_has_bounded_jog_state_and_emergency_controls(self) -> None:
        jog_buttons = [
            attributes
            for tag, attributes in self.document.elements
            if tag == "button" and "jog-button" in (attributes.get("class") or "")
        ]
        self.assertEqual(len(jog_buttons), 8)
        self.assertEqual(
            [button["data-axis"] for button in jog_buttons],
            ["Y", "X", "X", "Y", "Z", "Z", "A", "A"],
        )
        self.assertTrue(self.document.with_attribute("id", "jog-step"))
        jog_options = self.html.split('<select id="jog-step"', 1)[1].split(
            "</select>", 1
        )[0]
        jog_document = _Document()
        jog_document.feed(jog_options)
        jog_document.close()
        option_values = [
            attributes.get("value")
            for tag, attributes in jog_document.elements
            if tag == "option"
        ]
        self.assertEqual(option_values, ["0.01", "0.1", "1", "5", "10"])
        emergency = self.document.with_attribute("id", "emergency-stop")[0]
        self.assertIn("emergency-stop", emergency["class"])
        self.assertTrue(self.document.with_attribute("id", "machine-state"))
        for axis in ("x", "y", "z", "a"):
            self.assertTrue(self.document.with_attribute("id", f"position-{axis}"))
            self.assertTrue(
                self.document.with_attribute("id", f"secondary-position-{axis}")
            )
        self.assertTrue(self.document.with_attribute("id", "coordinate-system"))
        self.assertTrue(self.document.with_attribute("id", "coordinate-display-label"))
        for mode in ("mcs", "wcs"):
            button = self.document.with_attribute("id", f"coordinate-mode-{mode}")[0]
            self.assertEqual(button["type"], "button")
            self.assertIn("aria-pressed", button)
        self.assertIn('aria-label="Primary coordinate display"', self.html)
        self.assertIn("machine.machine_position", self.javascript)
        self.assertIn("machine.work_position", self.javascript)
        self.assertIn("machine.coordinate_system", self.javascript)
        self.assertIn("formatPosition", self.javascript)
        self.assertIn("toFixed(3)", self.javascript)
        self.assertIn("selectedCoordinateMode", self.javascript)
        self.assertIn("secondaryMode", self.javascript)
        self.assertIn("WCS (${machine.coordinate_system})", self.javascript)
        self.assertIn("coordinateModeButtons.MCS", self.javascript)
        self.assertIn("coordinateModeButtons.WCS", self.javascript)
        self.assertIn("machine: '/api/machine'", self.javascript)
        self.assertIn("window.setInterval(loadMachineStatus, 1000)", self.javascript)
        self.assertIn("machine.jog_available === true", self.javascript)
        self.assertIn("{action: 'emergency-stop'}", self.javascript)
        self.assertIn("{action: 'jog', axis, direction, step}", self.javascript)
        self.assertIn("details.push(currentMachineState)", self.javascript)

    def test_xy_jog_layout_matches_top_view_and_full_height_x_controls(self) -> None:
        self.assertIn(".y-negative { grid-column:2; grid-row:1; }", self.css)
        self.assertIn(".y-positive { grid-column:2; grid-row:3; }", self.css)
        self.assertIn(".x-negative { grid-column:1; grid-row:1 / 4; }", self.css)
        self.assertIn(".x-positive { grid-column:3; grid-row:1 / 4; }", self.css)

    def test_control_console_shows_cross_transport_activity_and_bounded_mdi(self) -> None:
        console = self.document.with_attribute("id", "machine-console")[0]
        self.assertEqual(console["role"], "log")
        mdi = self.document.with_attribute("id", "mdi-command")[0]
        self.assertEqual(mdi["maxlength"], "128")
        self.assertTrue(self.document.with_attribute("id", "send-mdi"))
        self.assertTrue(self.document.with_attribute("id", "console-filter"))
        self.assertTrue(self.document.with_attribute("id", "console-filter-questions"))
        question_filter = self.document.with_attribute("id", "console-filter-questions")[0]
        self.assertEqual(question_filter["type"], "checkbox")
        self.assertIn("Filter out '?'", self.html)
        self.assertTrue(self.document.with_attribute("id", "console-follow"))
        self.assertIn("console: '/api/console'", self.javascript)
        self.assertIn("?after=${machineConsoleSequence}", self.javascript)
        self.assertIn(
            "body: JSON.stringify({command, session_id: currentWebConsoleSession})",
            self.javascript,
        )
        self.assertIn("window.sessionStorage.getItem(storageKey)", self.javascript)
        self.assertIn("entry.dataset.sessionId", self.javascript)
        self.assertIn("consoleFilter.value === 'current'", self.javascript)
        self.assertIn("event.source === 'web'", self.javascript)
        self.assertIn("isCurrentWebSessionEvent", self.javascript)
        self.assertIn("shouldAppendMachineConsoleEvent", self.javascript)
        self.assertIn("discardOtherSessionEntries", self.javascript)
        self.assertIn("entry.dataset.currentSessionEvent", self.javascript)
        self.assertIn("event.direction !== 'response'", self.javascript)
        self.assertIn("consoleFilterQuestions.checked", self.javascript)
        self.assertIn("discardQuestionEntries", self.javascript)
        self.assertIn("entry.dataset.questionRequest", self.javascript)
        self.assertIn("machineConsoleSequence = Math.max", self.javascript)
        self.assertIn("if (machineConsolePaused) return", self.javascript)
        self.assertIn("['?', 'version', 'diagnose'].includes(command)", self.javascript)
        self.assertIn("setMachineConsolePaused(!machineConsolePaused)", self.javascript)
        self.assertIn("data-console-icon=\"pause\"", self.html)
        self.assertIn("data-console-icon=\"end\"", self.html)
        self.assertIn("window.setInterval(loadMachineConsole, 750)", self.javascript)
        self.assertIn("event.peer_address", self.javascript)
        self.assertIn("event.session_id", self.javascript)
        self.assertIn("connection slot ${Number(event.slot) + 1}", self.javascript)
        self.assertIn("session ${event.generation}", self.javascript)
        self.assertIn("marker.title = consoleSourceDetails(event)", self.javascript)
        self.assertIn("marker.tabIndex = 0", self.javascript)
        self.assertIn("document.createElementNS(namespace, 'svg')", self.javascript)
        self.assertIn("svg.setAttribute('viewBox', '0 0 16 16')", self.javascript)
        self.assertIn(".console-source-icon svg", self.css)
        self.assertIn(
            ".console-entry:not(.console-source-web)", self.css
        )
        self.assertIn(".console-source-web", self.css)
        self.assertIn(".console-icon-button.is-paused", self.css)
        self.assertIn("Pause stops new entries from being added", self.html)
        self.assertIn("discards traffic received while paused", self.html)
        self.assertIn("discards other sessions before they enter the browser log", self.html)
        self.assertIn("Filter out '?' keeps requests from this Web session", self.html)
        self.assertIn("not proof that it was executed", self.html)

    def test_machine_identity_updates_from_the_controller_model(self) -> None:
        self.assertTrue(self.document.with_attribute("id", "machine-model"))
        self.assertIn("COMMUNITY EDITION", self.html)
        self.assertIn("machine.model_name", self.javascript)
        self.assertIn("document.title = `${machine.model_name} | Community Edition`", self.javascript)
        self.assertIn("Communication firmware ${firmware.version}", self.javascript)
        self.assertIn("Motion firmware ${motionFirmwareVersion}", self.javascript)
        self.assertIn("Host name: ${host} (${address})", self.javascript)
        self.assertIn("window.location.hostname", self.javascript)
        self.assertIn("machine.motion_firmware_version", self.javascript)
        self.assertIn(
            "{action: 'identify', session_id: currentWebConsoleSession}",
            self.javascript,
        )
        self.assertIn("requestMachineIdentity()", self.javascript)

    def test_alarm_unlock_requires_a_choice_and_idle_before_safe_z(self) -> None:
        unlock = self.document.with_attribute("id", "unlock-machine")[0]
        self.assertIn("unlock-machine", unlock["class"])
        self.assertNotIn("hidden", unlock)
        self.assertTrue(self.document.with_attribute("id", "unlock-dialog"))
        self.assertIn("Unlock only", self.html)
        self.assertIn("Unlock and move Z to safe location", self.html)
        self.assertIn("machine.unlock_available === true", self.javascript)
        self.assertIn("{action: 'unlock'}", self.javascript)
        self.assertIn("{action: 'safe-z'}", self.javascript)
        self.assertIn("waitForMachineIdle()", self.javascript)
        self.assertIn("currentMachineState === 'Idle'", self.javascript)
        self.assertIn("Z was not moved", self.javascript)

    def test_bottom_machine_actions_include_home_unlock_and_confirmed_reset(self) -> None:
        actions = self.document.with_attribute("class", "machine-actions")[0]
        self.assertIsNotNone(actions)
        self.assertTrue(self.document.with_attribute("id", "home-machine"))
        self.assertTrue(self.document.with_attribute("id", "unlock-machine"))
        self.assertTrue(self.document.with_attribute("id", "sleep-machine"))
        self.assertTrue(self.document.with_attribute("id", "reset-machine"))
        self.assertTrue(self.document.with_attribute("id", "reset-dialog"))
        self.assertIn("The current machine state will be lost", self.html)
        self.assertIn("{action: 'home'}", self.javascript)
        self.assertIn("{action: waking ? 'wake' : 'sleep'}", self.javascript)
        self.assertIn("{action: 'reset'}", self.javascript)
        self.assertIn("machine.home_available === true", self.javascript)
        self.assertIn("machine.reset_available === true", self.javascript)
        self.assertIn("machine.sleep_available === true", self.javascript)
        self.assertIn("machine.wake_available === true", self.javascript)
        self.assertIn("sleepButton.textContent = sleeping ? 'Wake up' : 'Sleep'", self.javascript)
        self.assertIn("currentMachineState === 'Sleep'", self.javascript)
        self.assertIn("resetDialog.showModal()", self.javascript)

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
        self.assertIn("Other Settings", self.javascript)
        self.assertIn("Video stream and time-lapse recording.", self.javascript)
        self.assertNotIn("Mainboard Settings", self.javascript)
        self.assertNotIn("Controller Settings", self.javascript)
        self.assertNotIn("CNC Settings", self.javascript)
        self.assertNotIn("ESP32-local", self.javascript)
        self.assertNotIn("motion controller", self.javascript)
        self.assertIn("effectiveSettings", self.javascript)
        self.assertIn("latest values shown", self.javascript)
        self.assertIn("definitionFor(setting.key)?.group ?? 'other'", self.javascript)
        self.assertIn("localeCompare", self.javascript)
        advanced = self.document.with_attribute("id", "advanced-mode")[0]
        self.assertEqual(advanced["type"], "checkbox")
        self.assertEqual(advanced["role"], "switch")
        self.assertNotIn("checked", advanced)
        self.assertIn("appendSubgroup", self.javascript)
        self.assertIn("advanced settings hidden", self.javascript)
        self.assertIn("advancedMode.addEventListener('change', updateState)", self.javascript)
        self.assertIn(".advanced-toggle[hidden] { display:none; }", self.css)
        self.assertIn(
            "advancedMode.closest('.advanced-toggle').hidden = nextView !== 'table'",
            self.javascript,
        )

    def test_settings_schema_defines_user_labels_types_and_constraints(self) -> None:
        self.assertEqual(self.schema["version"], 4)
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
                presentation = definition.get("presentation", {})
                if "min" in presentation and "max" in presentation:
                    self.assertLessEqual(presentation["min"], presentation["max"])
                for option in definition.get("options", []):
                    self.assertIn("value", option)
                    self.assertTrue(option["label"])

        recording = self.schema["settings"]["*MAINBOARD.VIDEO_REC_FRAMESIZE"]
        self.assertEqual(recording["type"], "integer")
        self.assertIn(
            {"value": "14", "label": "1280 × 1024"}, recording["options"]
        )
        interval = self.schema["settings"]["*MAINBOARD.TIME_INTERVAL_FRAMES"]
        self.assertEqual(interval["presentation"]["unit"], "s")
        self.assertEqual(
            (interval["presentation"]["min"], interval["presentation"]["max"]),
            (1, 1000),
        )
        self.assertEqual(
            interval["presentation"]["suggestions"], [1, 3, 5, 10, 30, 60]
        )
        self.assertEqual(interval["presentation"]["storageMultiplier"], 1000)
        duration = self.schema["settings"]["*MAINBOARD.FRAMES_OF_ONE_FILE"]
        self.assertEqual(duration["label"], "Maximum recording file length")
        self.assertEqual(duration["presentation"]["transform"], "frame-duration")
        self.assertEqual(duration["presentation"]["unit"], "s")
        laser = self.schema["settings"]["LASER_MODULE_TEST_POWER"]["presentation"]
        self.assertEqual(
            (laser["min"], laser["max"], laser["step"], laser["storageMultiplier"]),
            (1, 100, 1, 0.01),
        )
        vacuum = self.schema["settings"]["SWITCH.VACUUM.DEFAULT_ON_VALUE"]
        self.assertEqual((vacuum["min"], vacuum["max"], vacuum["step"]), (0, 100, 10))
        fan = self.schema["settings"]["PLAYSPINDLEFANVALUE"]
        self.assertEqual((fan["min"], fan["max"], fan["step"]), (0, 100, 10))
        cooling = self.schema["settings"]["TEMPERATURESWITCH.SPINDLE.COOLDOWN_POWER_INIT"]
        self.assertEqual((cooling["min"], cooling["max"], cooling["step"]), (50, 100, 10))
        long_press = self.schema["settings"]["MAIN_BUTTON_LONG_PRESS_ENABLE"]
        self.assertEqual(
            {option["value"] for option in long_press["options"]},
            {"None", "Repeat", "Sleep", "ToolChange"},
        )
        self.assertEqual(long_press["label"], "Pressing the front main button will")
        self.assertEqual(
            long_press["options"][-1]["label"], "initiate a tool change"
        )

    def test_schema_can_hide_legacy_metadata_from_the_table(self) -> None:
        self.assertFalse(self.schema["settings"]["USER_SETTING_START"]["visible"])
        self.assertFalse(self.schema["settings"]["SD_OK"]["visible"])
        self.assertIn(
            "definitionFor(record.key)?.visible !== false", self.javascript
        )
        self.assertIn("configurationRaw: '/api/config/raw'", self.javascript)

    def test_schema_preserves_config_sections_and_advanced_boundary(self) -> None:
        sections = self.schema["sections"]
        listed = [key for section in sections for key in section["settings"]]
        self.assertEqual(len(listed), 81)
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(listed), set(self.schema["settings"]))
        self.assertEqual(
            [section["label"] for section in sections],
            [
                "Configuration",
                "Fixed settings",
                "Vacuum",
                "Light",
                "Safety",
                "Power management",
                "Coordinates",
                "Motion",
                "Wi-Fi",
                "Automatic tool changer",
                "Laser",
                "Z-probe",
                "Spindle",
                "Wireless probe",
                "Other settings for future use",
            ],
        )
        self.assertEqual(
            sum(len(section["settings"]) for section in sections if section["advanced"]),
            61,
        )
        by_key = {
            key: section
            for section in sections
            for key in section["settings"]
        }
        self.assertFalse(by_key["POWER.AUTO_SLEEP"]["advanced"])
        self.assertTrue(by_key["COORDINATE.ANCHOR1_X"]["advanced"])
        self.assertTrue(by_key["ATC.ACTION_MM"]["advanced"])
        self.assertFalse(by_key["SOFT_ENDSTOP.ENABLE"]["advanced"])
        for key in (
            "COORDINATE.TOOLRACK_Z",
            "EPSILON_MAX_RATE",
            "ATC.ACTION_MM",
            "WP.MIN_VOLTAGE",
        ):
            self.assertEqual(self.schema["settings"][key]["group"], "machine")
        for key in ("MAIN_BUTTON_LONG_PRESS_ENABLE", "PLAYSPINDLEFANVALUE"):
            self.assertEqual(self.schema["settings"][key]["group"], "other")

    def test_schema_drives_selects_and_numeric_input_validation(self) -> None:
        self.assertIn("/settings-schema.json", self.javascript)
        self.assertIn("definition?.options ? 'select' : 'input'", self.javascript)
        self.assertIn("const isBoolean = definition?.type === 'boolean'", self.javascript)
        self.assertIn("control.type = 'checkbox'", self.javascript)
        self.assertIn("control.checked ? 'true' : 'false'", self.javascript)
        self.assertIn("setControlValue(control, currentValue)", self.javascript)
        self.assertIn("boolean-toggle-input", self.javascript)
        self.assertIn("boolean-toggle-surface", self.javascript)
        self.assertIn("boolean-toggle-knob", self.javascript)
        self.assertIn("boolean-toggle", self.css)
        self.assertIn("width:98px", self.css)
        self.assertIn("flex:0 0 98px", self.css)
        self.assertIn("background:#65d6c4", self.css)
        self.assertIn("boolean-toggle-input:checked ~ .boolean-toggle-surface", self.css)
        self.assertIn("boolean-toggle-input:checked ~ .boolean-toggle-knob", self.css)
        self.assertIn("control.min = String(shown.min)", self.javascript)
        self.assertIn("control.max = String(shown.max)", self.javascript)
        self.assertIn("control.step = String(shown?.step", self.javascript)
        self.assertIn("definition?.label ?? setting.key", self.javascript)
        self.assertIn("storageMultiplier", self.javascript)
        self.assertIn("frame-duration", self.javascript)
        self.assertIn("Math.floor(numeric / intervalSeconds)", self.javascript)
        self.assertIn("document.createElement('datalist')", self.javascript)

    def test_table_save_validates_only_dirty_rows_and_checks_server_result(self) -> None:
        self.assertIn("const dirtyRows = [...settings.querySelectorAll('.setting-row')].filter(rowIsDirty)", self.javascript)
        self.assertNotIn("if (!settingsForm.reportValidity()) return false", self.javascript)
        self.assertIn("invalidControl.reportValidity()", self.javascript)
        self.assertIn("result?.ok !== true", self.javascript)
        self.assertIn("No changes to save", self.javascript)
        self.assertIn("save.disabled = false", self.javascript)
        self.assertIn("save.addEventListener('click'", self.javascript)
        self.assertIn("save.setAttribute('aria-disabled'", self.javascript)

    def test_raw_editor_requires_explicit_validated_whole_file_save(self) -> None:
        self.assertTrue(self.document.with_attribute("id", "raw-editor"))
        self.assertTrue(self.document.with_attribute("id", "unsaved-dialog"))
        self.assertTrue(self.document.with_attribute("class", "reset secondary"))
        self.assertIn("/api/config/raw", self.javascript)
        self.assertIn("Replace the complete config.txt", self.javascript)
        self.assertIn("result.status !== 'valid'", self.javascript)
        self.assertIn("Line ${result.line}", self.javascript)
        self.assertIn("unsavedChoice", self.javascript)
        self.assertIn("beforeunload", self.javascript)
        self.assertIn("is-modified", self.javascript)

    def test_both_binary_update_endpoints_are_explicit(self) -> None:
        endpoints = {
            attributes.get("data-endpoint"): attributes.get("data-field")
            for _, attributes in self.document.elements
            if attributes.get("class") == "update-card"
        }
        self.assertEqual(endpoints, {"/update": "firmware", "/updateffs": "spiffs"})
        update_buttons = self.document.with_attribute("class", "update-submit")
        self.assertEqual(len(update_buttons), 2)
        self.assertTrue(all("disabled" in button for button in update_buttons))
        self.assertTrue(self.document.with_attribute("id", "upload-dialog"))
        self.assertIn("Install and restart", self.html)
        self.assertIn("XMLHttpRequest", self.javascript)
        self.assertIn("uploadChoice(fileName, kind)", self.javascript)
        self.assertIn("dialog.showModal()", self.javascript)
        self.assertIn("if (!await uploadChoice(file.name, kind)) return", self.javascript)
        self.assertNotIn("window.confirm(`Install", self.javascript)
        self.assertIn("#upload-dialog .dialog-actions button", self.css)
        self.assertIn("button.disabled = uploading || !fileInput.files[0]", self.javascript)
        self.assertIn("fileInput.disabled = uploading", self.javascript)
        self.assertIn("addEventListener('change'", self.javascript)
        self.assertIn("new AbortController()", self.javascript)
        self.assertIn("controller.abort()", self.javascript)
        self.assertIn("window.clearTimeout(timeout)", self.javascript)
        self.assertIn("{cache: 'no-store', signal}", self.javascript)
        self.assertIn("waitForWebServerRestart(previousBootId)", self.javascript)
        self.assertIn("bootId !== previousBootId", self.javascript)
        self.assertIn("fetch('/', {cache: 'no-store', signal})", self.javascript)
        self.assertIn("fetch('/app.js', {cache: 'no-store', signal})", self.javascript)
        self.assertIn("Date.now() - readySince >= 1500", self.javascript)
        self.assertIn("window.location.reload()", self.javascript)
        self.assertIn("automatic reconnection timed out", self.javascript)

    def test_web_ui_version_is_loaded_and_shown_in_the_shared_footer(self) -> None:
        self.assertEqual(set(self.version), {"version"})
        self.assertRegex(
            self.version["version"],
            r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$",
        )
        self.assertTrue(self.document.with_attribute("id", "webui-version"))
        self.assertIn('webUiVersion: \'/version.json\'', self.javascript)
        self.assertIn("loadWebUiVersion();", self.javascript)
        self.assertIn("`v${payload.version}`", self.javascript)
        self.assertIn(".webui-footer", self.css)


if __name__ == "__main__":
    unittest.main()
