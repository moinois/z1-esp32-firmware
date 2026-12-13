"""Static web UI and configuration API checks on the installed SPIFFS image."""

from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import time

import pytest

from tests.hardware.hil_file_transfer import (
    FileTransferError,
    download_file,
    upload_file,
)
from tests.hardware.hil_protocol import GENERAL_COMMAND


WEBUI_VERSION = json.loads(
    (Path(__file__).resolve().parents[2] / "webui" / "version.json").read_text(
        encoding="utf-8"
    )
)["version"]


def _request(
    host: str,
    method: str,
    path: str,
    body: bytes | None = None,
    content_type: str | None = None,
    timeout: float = 8.0,
) -> tuple[int, str, bytes]:
    """Performs one bounded HTTP request against the main web server."""

    headers = {"Content-Type": content_type} if content_type else {}
    connection = http.client.HTTPConnection(host, 80, timeout=timeout)
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response.getheader("Content-Type", ""), response.read()
    finally:
        connection.close()


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.http
@pytest.mark.requirement("WEB-011")
def test_installed_configuration_ui_assets(tcp_host: str) -> None:
    """Requires the packaged Web UI assets to be served with legacy MIME rules."""

    for path, expected_type, marker in (
        ("/", "text/html", b"Firmware and Web UI updates"),
        ("/app.css", "text/css", b".settings-table"),
        ("/app.js", "application/javascript", b"Camera Settings"),
        # WEB-012 uses substring matching, so `.json` matches `.js` first.
        ("/settings-schema.json", "application/javascript", b'"value": "14"'),
        (
            "/version.json",
            "application/javascript",
            f'"version": "{WEBUI_VERSION}"'.encode(),
        ),
    ):
        status, content_type, body = _request(tcp_host, "GET", path)
        assert status == 200
        assert content_type == expected_type
        assert marker in body


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.http
@pytest.mark.requirement("WEB-011")
def test_large_static_asset_completes_without_transport_stall(tcp_host: str) -> None:
    """Times an explicitly selected local asset without publishing its path."""

    asset_path = os.getenv("Z1_HIL_STATIC_ASSET")
    if not asset_path:
        pytest.skip("set Z1_HIL_STATIC_ASSET to an installed static asset path")
    if not asset_path.startswith("/"):
        pytest.fail("Z1_HIL_STATIC_ASSET must be an absolute HTTP path")
    timeout = float(os.getenv("Z1_HIL_STATIC_ASSET_TIMEOUT", "60"))
    if timeout <= 0.0:
        pytest.fail("Z1_HIL_STATIC_ASSET_TIMEOUT must be greater than zero")

    started = time.monotonic()
    status, _, body = _request(tcp_host, "GET", asset_path, timeout=timeout)
    elapsed = time.monotonic() - started

    assert status == 200
    assert body
    assert elapsed < timeout, f"static response stalled for {elapsed:.3f} seconds"


@pytest.mark.hardware
@pytest.mark.readonly
@pytest.mark.http
@pytest.mark.controller
@pytest.mark.requirement("PROJ-WEBUI-001")
def test_machine_identity_uses_the_controller_model(tcp_host: str) -> None:
    """Requests the LPC model and requires the matching Z1-family API name."""

    request = json.dumps({"action": "identify"}).encode()
    status, content_type, body = _request(
        tcp_host, "POST", "/api/machine", request, "application/json"
    )
    assert (status, content_type, body) == (
        200,
        "application/json",
        b'{"status":"accepted"}',
    )

    deadline = time.monotonic() + 5.0
    observed = None
    while time.monotonic() < deadline:
        status, content_type, body = _request(tcp_host, "GET", "/api/machine")
        assert status == 200
        assert content_type == "application/json"
        observed = json.loads(body)
        if observed.get("model_id") in {3, 4}:
            break
        time.sleep(0.1)

    assert observed is not None
    assert observed["model_name"] == {
        3: "Makera Z1",
        4: "Makera Z1 Pro",
    }[observed["model_id"]]


@pytest.mark.hardware
@pytest.mark.mutating
@pytest.mark.http
@pytest.mark.sd
@pytest.mark.requirement("CFG-010")
@pytest.mark.requirement("CFG-030")
def test_configuration_api_reads_validates_and_persists(
    tcp_host: str, protocol_client, sd_fixture
) -> None:
    """Updates one fixture setting and restores the prior configuration bytes."""

    assert os.environ["Z1_ALLOW_MUTATION"] == "1"
    fixture = (
        b"### HIL web configuration\n"
        b"HILVALUE before\n"
        b"UNCHANGED keep # retained comment\n"
    )
    try:
        original = download_file(protocol_client, "/sd/config.txt")
    except FileTransferError:
        original = None
    try:
        upload_file(protocol_client, "/sd/config.txt", fixture)
        status, content_type, body = _request(tcp_host, "GET", "/api/config/raw")
        assert (status, content_type, body) == (200, "text/plain", fixture)

        invalid_raw = b"GOOD value\nBROKEN\nLATER value\n"
        status, content_type, body = _request(
            tcp_host, "POST", "/api/config/raw", invalid_raw, "text/plain"
        )
        rejection = json.loads(body)
        assert status == 422
        assert content_type == "application/json"
        assert rejection == {
            "status": "invalid",
            "saved": False,
            "line": 2,
            "error": "Setting has no equals or space delimiter",
        }
        assert download_file(protocol_client, "/sd/config.txt") == fixture

        raw_replacement = (
            b"# Raw editor fixture\n"
            b"HILVALUE before\n"
            b"DUPLICATE first\n"
            b"DUPLICATE second\n"
            b"UNCHANGED keep # retained comment\n"
        )
        status, content_type, body = _request(
            tcp_host, "POST", "/api/config/raw", raw_replacement, "text/plain"
        )
        assert status == 200
        assert content_type == "application/json"
        assert json.loads(body) == {"status": "valid", "saved": True}
        assert download_file(protocol_client, "/sd/config.txt") == raw_replacement

        status, content_type, body = _request(tcp_host, "GET", "/api/config")
        assert status == 200
        assert content_type == "application/json"
        settings = {item["key"]: item["value"] for item in json.loads(body)["settings"]}
        assert settings["HILVALUE"] == "before"
        assert settings["UNCHANGED"] == "keep"
        assert settings["DUPLICATE"] == "second"
        assert "###" not in settings

        request = json.dumps({"key": "HILVALUE", "value": "after"}).encode()
        status, content_type, body = _request(
            tcp_host, "POST", "/api/config", request, "application/json"
        )
        assert (status, content_type, body) == (200, "application/json", b'{"ok":true}')
        stored = download_file(protocol_client, "/sd/config.txt")
        assert b"HILVALUE after\n" in stored
        assert b"UNCHANGED keep # retained comment\n" in stored

        duplicate = json.dumps({"key": "DUPLICATE", "value": "same"}).encode()
        status, content_type, body = _request(
            tcp_host, "POST", "/api/config", duplicate, "application/json"
        )
        assert (status, content_type, body) == (200, "application/json", b'{"ok":true}')
        stored = download_file(protocol_client, "/sd/config.txt")
        assert stored.count(b"DUPLICATE same\n") == 2

        added = json.dumps({"key": "WEB.ADDED", "value": "new value"}).encode()
        status, content_type, body = _request(
            tcp_host, "POST", "/api/config", added, "application/json"
        )
        assert (status, content_type, body) == (200, "application/json", b'{"ok":true}')
        stored = download_file(protocol_client, "/sd/config.txt")
        assert stored.endswith(b"WEB.ADDED new value\n")

        invalid = json.dumps({"key": "HILVALUE", "value": "bad\nline"}).encode()
        status, _, body = _request(
            tcp_host, "POST", "/api/config", invalid, "application/json"
        )
        assert status == 400
        assert body == b"Invalid configuration key or value"
    finally:
        if original is None:
            protocol_client.exchange(GENERAL_COMMAND, b"rm /sd/config.txt", 4.0)
        else:
            upload_file(protocol_client, "/sd/config.txt", original)
            assert download_file(protocol_client, "/sd/config.txt") == original
