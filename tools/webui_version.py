#!/usr/bin/env python3
"""Validates and bumps the independently versioned Web UI."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re


SEMVER_PATTERN = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
DEFAULT_VERSION_PATH = Path(__file__).resolve().parents[1] / "webui" / "version.json"


@dataclass(frozen=True)
class WebUiVersion:
    """A release-style SemVer core used by the browser UI."""

    major: int
    minor: int
    patch: int

    @property
    def text(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    @property
    def tag(self) -> str:
        return f"v{self.text}"

    def bump(self, component: str) -> "WebUiVersion":
        if component == "patch":
            return WebUiVersion(self.major, self.minor, self.patch + 1)
        if component == "minor":
            return WebUiVersion(self.major, self.minor + 1, 0)
        if component == "major":
            return WebUiVersion(self.major + 1, 0, 0)
        raise ValueError(f"unknown Web UI version component: {component}")


def load_webui_version(path: Path = DEFAULT_VERSION_PATH) -> WebUiVersion:
    """Loads one exact numeric SemVer value from the shipped JSON resource."""

    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) != {"version"}:
        raise ValueError("Web UI version file must contain only a version field")
    text = value["version"]
    match = SEMVER_PATTERN.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        raise ValueError("Web UI version must be numeric SemVer without a leading v")
    return WebUiVersion(*(int(component) for component in match.groups()))


def write_webui_version(path: Path, version: WebUiVersion) -> None:
    """Atomically replaces the browser-readable version resource."""

    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps({"version": version.text}, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "bump",
        nargs="?",
        choices=("patch", "minor", "major"),
        help="bump the selected component before printing the resulting tag",
    )
    parser.add_argument(
        "--path", type=Path, default=DEFAULT_VERSION_PATH, help=argparse.SUPPRESS
    )
    args = parser.parse_args()

    version = load_webui_version(args.path)
    if args.bump:
        version = version.bump(args.bump)
        write_webui_version(args.path, version)
    print(version.tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
