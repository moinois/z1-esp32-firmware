#!/usr/bin/env python3
"""Validates the firmware release version used by GitHub Actions."""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from tools.firmware_version import FirmwareVersion, load_firmware_version


_NUMERIC = r"(?:0|[1-9][0-9]*)"
_IDENTIFIER = rf"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
RELEASE_VERSION_PATTERN = re.compile(
    rf"^(?P<major>{_NUMERIC})\."
    rf"(?P<minor>{_NUMERIC})\."
    rf"(?P<revision>{_NUMERIC})"
    rf"(?P<community>c)?"
    rf"(?P<prerelease>-(?:{_IDENTIFIER})(?:\.(?:{_IDENTIFIER}))*)?"
    rf"(?P<build>\+(?:[0-9A-Za-z-]+)(?:\.[0-9A-Za-z-]+)*)?$"
)


@dataclass(frozen=True)
class ReleaseVersion:
    """A firmware release version with the project's optional community marker."""

    major: int
    minor: int
    revision: int
    community: bool
    prerelease: str | None
    build: str | None

    @property
    def numeric_text(self) -> str:
        return f"{self.major}.{self.minor}.{self.revision}"

    @property
    def encoded(self) -> int:
        return (self.major << 16) | (self.minor << 8) | self.revision


def parse_release_version(text: str) -> ReleaseVersion:
    """Parse SemVer with an optional lowercase ``c`` community marker.

    The marker is deliberately between the numeric core and any prerelease or
    build metadata, e.g. ``0.1.13c-beta.1``. It is a project release-tag
    convention and is not included in the numeric firmware header.
    """

    match = RELEASE_VERSION_PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(
            "release version must be SemVer with an optional lowercase c "
            "community marker after the numeric core (for example "
            "0.1.13c-beta.1)"
        )

    values = match.groupdict()
    return ReleaseVersion(
        major=int(values["major"]),
        minor=int(values["minor"]),
        revision=int(values["revision"]),
        community=values["community"] == "c",
        prerelease=values["prerelease"],
        build=values["build"],
    )


def validate_against_configured(
    release: ReleaseVersion, configured: FirmwareVersion
) -> None:
    """Require both release identity and community profile to match the build."""

    if release.numeric_text != configured.text:
        raise ValueError(
            f"release numeric version {release.numeric_text} does not match "
            f"configured firmware version {configured.text}"
        )
    if release.community != configured.community:
        expected = "with" if configured.community else "without"
        actual = "with" if release.community else "without"
        raise ValueError(
            f"release version must be {expected} the community marker c; "
            f"configured VERSION_COMMUNITY={str(configured.community).lower()} "
            f"but the release is {actual} it"
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="release version without a leading v")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "firmware-version.conf",
        help="firmware version configuration to validate against",
    )
    parser.add_argument(
        "--format", choices=("numeric", "encoded"), default="encoded"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        release = parse_release_version(args.version)
        configured = load_firmware_version(args.config)
        validate_against_configured(release, configured)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error

    if args.format == "numeric":
        print(release.numeric_text)
    else:
        print(f"0x{release.encoded:08X}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
