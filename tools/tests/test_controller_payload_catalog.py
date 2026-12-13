"""Tests for the approved LPC payload catalog."""

from pathlib import Path

from tools.controller_payload_catalog import encoded_version, load_catalog, resolve_payload, workflow_options


def test_catalog_and_workflow_options_are_synchronized() -> None:
    catalog = load_catalog(Path("release/controller-payloads.json"))
    workflow = Path(".github/workflows/release-firmware.yml").read_text(encoding="utf-8")
    assert workflow_options(workflow) == [
        "None (do not update LPC)",
        *(str(payload["display_name"]) for payload in catalog.values()),
    ]


def test_official_payload_identity_and_encoded_version() -> None:
    payload = load_catalog(Path("release/controller-payloads.json"))["official-z1-v1.1.2"]
    assert payload["sha256"] == "50169068a4021795f3424e0423606f323f84026c2705c0a18f010990fca6b18e"
    assert encoded_version(str(payload["firmware_version"])) == 0x00010102
    payload_id, resolved = resolve_payload(load_catalog(Path("release/controller-payloads.json")), str(payload["display_name"]))
    assert payload_id == "official-z1-v1.1.2"
    assert resolved == payload


def test_community_z1_payload_uses_numeric_header_version_and_exact_release() -> None:
    payload = load_catalog(Path("release/controller-payloads.json"))["community-z1-v2.3.1c"]
    assert payload["tag"] == "2.3.1c"
    assert payload["asset"] == "firmware-z1-2.3.1c.bin"
    assert payload["sha256"] == "ceebfc7bc35799426871e70833fd24bea18cd1d0e36b1f42172b465382471060"
    assert encoded_version(str(payload["firmware_version"])) == 0x00020301
