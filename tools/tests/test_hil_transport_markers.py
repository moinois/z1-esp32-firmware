"""Guards the boundary between native-USB and transport-neutral HIL."""

from __future__ import annotations

import ast
from pathlib import Path


HARDWARE_TESTS = Path(__file__).parents[2] / "tests" / "hardware"


def _test_functions():
    """Yields every collected-style test function and its source path."""

    for path in sorted(HARDWARE_TESTS.glob("test_*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test_"):
                    yield path, node


def _has_marker(node: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> bool:
    """Returns whether one function carries the named pytest marker."""

    expected = f"pytest.mark.{name}"
    return any(expected in ast.unparse(item) for item in node.decorator_list)


def test_native_usb_fixtures_are_always_explicitly_marked() -> None:
    """Prevents a native USB dependency from hiding in a generic HIL group."""

    failures = []
    for path, node in _test_functions():
        fixtures = {argument.arg for argument in node.args.args}
        if fixtures & {"usb_client", "usb_device"} and not _has_marker(node, "usb"):
            failures.append(f"{path.name}::{node.name}")
    assert not failures, failures


def test_transport_neutral_fixture_is_not_marked_as_native_usb() -> None:
    """Keeps protocol-only tests runnable through the selected TCP client."""

    failures = []
    for path, node in _test_functions():
        fixtures = {argument.arg for argument in node.args.args}
        if "protocol_client" in fixtures and _has_marker(node, "usb"):
            failures.append(f"{path.name}::{node.name}")
    assert not failures, failures
