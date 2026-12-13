"""Discovery, safety gates, and requirement reporting for HIL tests."""

from __future__ import annotations

import json
import http.client
import os
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List

import pytest

from tests.hardware.hil_config import (
    load_hil_environment,
    native_usb_fixture_enabled,
    resolve_target_ipv4,
)
from tests.hardware.hil_protocol import (
    ProtocolClient,
    TcpProtocolClient,
    UsbProtocolClient,
    find_native_usb_device,
    select_protocol_transport,
)
from tests.hardware.hil_websocket import open_video_socket


_native_usb_seen = False
_hil_config = load_hil_environment()


def pytest_addoption(parser: pytest.Parser) -> None:
    """Registers the optional requirement-level JSON evidence destination."""

    group = parser.getgroup("Makera Z1 hardware")
    group.addoption(
        "--hil-report",
        metavar="PATH",
        help="write requirement-level HIL PASS/FAIL/SKIP results as JSON",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Initializes per-session storage for hardware requirement outcomes."""

    config._z1_hil_results = []  # type: ignore[attr-defined]


@pytest.fixture
def hil_evidence(request: pytest.FixtureRequest) -> Callable[[Dict[str, Any]], None]:
    """Records JSON-safe observations for the optional HIL report."""

    observations: List[Dict[str, Any]] = []
    observation_lock = threading.Lock()
    request.node._z1_hil_evidence = observations  # type: ignore[attr-defined]

    def record(observation: Dict[str, Any]) -> None:
        # Validate at the call site so an unusable evidence record fails the
        # test that produced it instead of failing only at session shutdown.
        json.dumps(observation, sort_keys=True)
        with observation_lock:
            observations.append(observation)

    return record


def pytest_report_header() -> str:
    """Reports the local configuration source without exposing its values."""

    if not _hil_config.found:
        return f"HIL configuration: {_hil_config.path} (not found)"
    details = f"{len(_hil_config.loaded_keys)} setting(s) loaded"
    if _hil_config.overridden_keys:
        details += f", {len(_hil_config.overridden_keys)} process override(s)"
    return f"HIL configuration: {_hil_config.path} ({details})"


def pytest_collection_modifyitems(items: List[pytest.Item]) -> None:
    """Applies explicit environment gates to mutating and destructive cases."""

    allow_motion = os.getenv("Z1_ALLOW_MOTION") == "1"
    allow_mutation = os.getenv("Z1_ALLOW_MUTATION") == "1"
    allow_destructive = os.getenv("Z1_ALLOW_DESTRUCTIVE") == "1"
    allow_large_file = os.getenv("Z1_RUN_LARGE_FILE_UPLOAD") == "1"
    for item in items:
        if item.get_closest_marker("motion") and not allow_motion:
            item.add_marker(pytest.mark.skip(
                reason="motion HIL test requires Z1_ALLOW_MOTION=1"
            ))
        elif item.get_closest_marker("large_file") and not allow_large_file:
            item.add_marker(pytest.mark.skip(
                reason="large-file HIL requires Z1_RUN_LARGE_FILE_UPLOAD=1"
            ))
        elif item.get_closest_marker("destructive") and not allow_destructive:
            item.add_marker(pytest.mark.skip(
                reason="destructive HIL test requires Z1_ALLOW_DESTRUCTIVE=1"
            ))
        elif item.get_closest_marker("mutating") and not allow_mutation:
            item.add_marker(pytest.mark.skip(
                reason="mutating HIL test requires Z1_ALLOW_MUTATION=1"
            ))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Iterator[None]:
    """Collects terminal hardware outcomes together with requirement markers."""

    outcome = yield
    report = outcome.get_result()
    if not item.get_closest_marker("hardware"):
        return
    if report.when == "setup" and report.passed:
        return
    if report.when not in ("setup", "call"):
        return
    requirements = [
        str(value)
        for marker in item.iter_markers("requirement")
        for value in marker.args
    ]
    status = "PASS" if report.passed else "SKIP" if report.skipped else "FAIL"
    result = {
        "test": item.nodeid,
        "requirements": requirements,
        "status": status,
        "detail": str(report.longrepr) if not report.passed else "",
    }
    evidence = getattr(item, "_z1_hil_evidence", None)
    if evidence:
        # Preserve observation order: status transitions and concurrent arrival
        # order are evidence, not presentation details to sort away.
        result["evidence"] = list(evidence)
    item.config._z1_hil_results.append(result)  # type: ignore[attr-defined]


def pytest_sessionfinish(session: pytest.Session) -> None:
    """Writes the optional deterministic JSON evidence report after all tests."""

    destination = session.config.getoption("--hil-report")
    if not destination:
        return
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(session.config._z1_hil_results, indent=2, sort_keys=True) + "\n",  # type: ignore[attr-defined]
        encoding="utf-8",
    )


@pytest.fixture
def usb_device() -> Iterator[Any]:
    """Provides a fresh handle because USB-reset tests invalidate old handles."""

    global _native_usb_seen
    try:
        usb_enabled = native_usb_fixture_enabled()
    except ValueError as error:
        pytest.fail(str(error))
    if not usb_enabled:
        pytest.skip(
            "native USB is not declared for the selected network target; "
            "set Z1_HIL_USB=1 only when it is the same device"
        )
    device, reason = find_native_usb_device()
    if device is None and _native_usb_seen:
        deadline = time.monotonic() + 15.0
        while device is None and time.monotonic() < deadline:
            time.sleep(0.25)
            device, reason = find_native_usb_device()
    if device is None:
        pytest.skip(reason or "native USB device unavailable")
    _native_usb_seen = True
    try:
        yield device
    finally:
        try:
            usb_util = __import__("usb.util", fromlist=["dispose_resources"])
            usb_util.dispose_resources(device)
        except Exception:
            pass


@pytest.fixture
def usb_client(usb_device: Any) -> UsbProtocolClient:
    """Wraps the current native USB handle or skips when it cannot be claimed."""

    try:
        return UsbProtocolClient(usb_device)
    except Exception as error:
        pytest.skip(f"native USB interface could not be opened: {error}")


@pytest.fixture(scope="session")
def sd_fixture() -> None:
    """Requires an explicitly declared physical or mock SD capability."""

    if os.getenv("Z1_HIL_SD") != "1" and os.getenv("Z1_HIL_MOCK_SD") != "1":
        pytest.skip(
            "SD storage not declared with Z1_HIL_SD=1 or Z1_HIL_MOCK_SD=1"
        )


@pytest.fixture(scope="session")
def physical_sd_fixture() -> None:
    """Requires an explicitly declared physical SD reader and card."""

    if os.getenv("Z1_HIL_SD") != "1":
        pytest.skip("physical SD not declared with Z1_HIL_SD=1")


@pytest.fixture
def protocol_client(request: pytest.FixtureRequest) -> Iterator[ProtocolClient]:
    """Selects one framed transport without changing protocol assertions.

    ``auto`` prefers an explicitly addressed TCP target, then an already
    enumerated native USB target, and finally TCP discovery. Tests that prove
    USB behavior continue to request ``usb_client`` directly.
    """

    requested = os.getenv("Z1_HIL_TRANSPORT", "auto")
    explicit_tcp = bool(os.getenv("Z1_HIL_HOST"))
    device = None
    if requested.lower() == "auto" and not explicit_tcp:
        device, _ = find_native_usb_device()
    try:
        selected = select_protocol_transport(
            requested,
            explicit_tcp_host=explicit_tcp,
            native_usb_available=device is not None,
        )
    except ValueError as error:
        pytest.fail(str(error))

    if selected == "usb":
        yield request.getfixturevalue("usb_client")
        return

    client = TcpProtocolClient(request.getfixturevalue("tcp_host"))
    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def sd_client(protocol_client: ProtocolClient) -> ProtocolClient:
    """Retains the storage fixture name as an alias of the common client."""

    return protocol_client


@pytest.fixture(scope="session")
def tcp_host() -> str:
    """Discovers the station address or resolves the configured target once."""

    configured = os.getenv("Z1_HIL_HOST")
    if configured:
        try:
            return resolve_target_ipv4(configured)
        except ValueError as error:
            pytest.fail(str(error))

    discovery_port = 3333
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        # MakeraStudio normally listens to the same station announcements.
        # macOS requires REUSEPORT as well as REUSEADDR for the HIL listener to
        # coexist with that production client instead of failing at bind().
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    listener.bind(("", discovery_port))
    listener.settimeout(0.25)
    try:
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            try:
                payload, _ = listener.recvfrom(128)
            except socket.timeout:
                continue
            fields = payload.decode("utf-8", errors="strict").split(",")
            if len(fields) != 5 or fields[2] != "2222":
                continue
            candidate = fields[1]
            try:
                socket.inet_aton(candidate)
                with socket.create_connection((candidate, 2222), timeout=0.25):
                    return candidate
            except (OSError, UnicodeError):
                continue
    finally:
        listener.close()
    pytest.skip(
        "TCP/HTTP target not discovered; set Z1_HIL_HOST to override discovery"
    )


@pytest.fixture(scope="session")
def tcp_client(tcp_host: str) -> TcpProtocolClient:
    """Creates a fresh framed TCP client for one test function."""

    return TcpProtocolClient(tcp_host)


@pytest.fixture(scope="session")
def network_mock_fixture() -> None:
    """Requires firmware built with the deterministic network fault adapter."""

    if os.getenv("Z1_HIL_MOCK_NETWORK") != "1":
        pytest.skip("network fault HIL requires Z1_HIL_MOCK_NETWORK=1")


@pytest.fixture(scope="session")
def camera_fixture(tcp_host: str) -> Iterator[None]:
    """Initializes and detects the camera through the normative public APIs.

    LIVE-010 reserves the one camera-startup attempt for the first video
    WebSocket upgrade or preview ``open``. A resolution POST alone must not be
    treated as a hardware probe because CAM-006 only applies it to an already
    initialized sensor.
    """
    try:
        video = open_video_socket(tcp_host)
    except (AssertionError, OSError) as error:
        pytest.skip(f"camera initialization through /ws_video failed: {error}")
    try:
        connection = http.client.HTTPConnection(tcp_host, 80, timeout=5.0)
        try:
            connection.request(
                "POST",
                "/api/camera/resolution",
                body=b'{"resolution":10}',
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            body = response.read()
        except OSError as error:
            pytest.skip(f"camera capability endpoint unavailable: {error}")
        finally:
            connection.close()
        if response.status == 200:
            yield None
            return
        if response.status == 500 and body == b"Failed to set framesize":
            pytest.skip("initialized camera did not accept the normative frame size")
        pytest.fail(
            f"unexpected camera capability response: HTTP {response.status} {body!r}"
        )
    finally:
        # Keep the initialization socket alive for the session. Closing it
        # immediately can race its asynchronous LIVE-008 stop against the
        # first test socket when ESP-IDF reuses the descriptor number.
        video.close()


@pytest.fixture(scope="session")
def physical_camera_fixture(camera_fixture: None) -> None:
    """Requires an explicitly declared physical camera after API detection."""

    if os.getenv("Z1_HIL_CAMERA") != "1":
        pytest.skip("physical camera not declared with Z1_HIL_CAMERA=1")
