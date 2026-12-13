#!/usr/bin/env python3
"""Loads and reports the authoritative mainboard firmware version."""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

VERSION_KEYS = {
    "VERSION_MAJOR",
    "VERSION_MINOR",
    "VERSION_REVISION",
    "VERSION_COMMUNITY",
}
VERSION_LINE = re.compile(r"^([A-Z_]+)=([^\s]+)$")


@dataclass(frozen=True)
class FirmwareVersion:
    """Validated numeric firmware identity and its community marker."""

    major: int
    minor: int
    revision: int
    community: bool

    @property
    def encoded(self) -> int:
        """Returns the three version bytes encoded in the aggregate field."""

        return (self.major << 16) | (self.minor << 8) | self.revision

    @property
    def encoded_hex(self) -> str:
        """Returns the aggregate field in its auditable eight-digit form."""

        return f"0x{self.encoded:08X}"

    @property
    def text(self) -> str:
        """Returns the numeric dotted version without a profile marker."""

        return f"{self.major}.{self.minor}.{self.revision}"

    def reported_text(self, community: bool | None = None) -> str:
        """Returns the version exposed by the selected build profile."""

        effective = self.community if community is None else community
        return self.text + ("c" if effective else "")


def load_firmware_version(path: Path) -> FirmwareVersion:
    """Loads the strict key-value version format without executing it as shell code."""

    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = VERSION_LINE.fullmatch(line)
        if match is None:
            raise ValueError(f"invalid version configuration line {line_number}")
        key, value = match.groups()
        if key not in VERSION_KEYS:
            raise ValueError(f"unknown version configuration key: {key}")
        if key in values:
            raise ValueError(f"duplicate version configuration key: {key}")
        values[key] = value

    missing = VERSION_KEYS.difference(values)
    if missing:
        raise ValueError(
            "missing version configuration key(s): " + ", ".join(sorted(missing))
        )

    components: list[int] = []
    for key in ("VERSION_MAJOR", "VERSION_MINOR", "VERSION_REVISION"):
        value = values[key]
        if re.fullmatch(r"0|[1-9][0-9]*", value) is None:
            raise ValueError(f"{key} must be an unsigned decimal byte")
        component = int(value, 10)
        if component > 0xFF:
            raise ValueError(f"{key} must fit in one byte")
        components.append(component)

    community_value = values["VERSION_COMMUNITY"]
    if community_value not in {"true", "false"}:
        raise ValueError("VERSION_COMMUNITY must be true or false")

    return FirmwareVersion(
        major=components[0],
        minor=components[1],
        revision=components[2],
        community=community_value == "true",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "firmware-version.conf",
        help="version configuration to read",
    )
    parser.add_argument(
        "--format",
        choices=("encoded", "numeric", "reported"),
        default="reported",
        help="value to print",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        version = load_firmware_version(args.config)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error

    if args.format == "encoded":
        print(version.encoded_hex)
    elif args.format == "numeric":
        print(version.text)
    else:
        print(version.reported_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
