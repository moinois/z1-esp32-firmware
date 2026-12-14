#!/usr/bin/env python3
"""Builds firmware with an explicit, arbitrary live/mock hardware selection."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Mapping, Sequence, Set, Tuple

if __package__:
    from .firmware_version import FirmwareVersion, load_firmware_version
else:
    from firmware_version import FirmwareVersion, load_firmware_version

MOCK_CONFIG_PATTERN = re.compile(r"^config Z1_MOCK_([A-Z0-9_]+)_HARDWARE$", re.MULTILINE)
GLOBAL_MOCK_CONFIG = "CONFIG_Z1_MOCK_ALL_HARDWARE"
DEFAULT_WEBUI_DIRECTORY = "webui"
ALTERNATE_WEBUI_DIRECTORY = "webui-alt"
SPEC_PARTITION_TABLE = "partitions.csv"
DEVELOPMENT_PARTITION_TABLE = "partitions-dev.csv"


def application_binary(build_directory: Path) -> Path:
    """Returns the generated application binary named by ESP-IDF metadata."""

    description_path = build_directory / "project_description.json"
    description = json.loads(description_path.read_text(encoding="utf-8"))
    relative = Path(description["app_bin"])
    candidate = (build_directory / relative).resolve()
    resolved_build = build_directory.resolve()
    if candidate.parent != resolved_build or not candidate.is_file():
        raise ValueError(
            "ESP-IDF application binary must exist directly inside the build directory"
        )
    return candidate


def release_package_command(
    root: Path, build_directory: Path, version: FirmwareVersion
) -> list[str]:
    """Builds the aggregate-packager invocation for one successful build."""

    firmware_path = application_binary(build_directory)
    return [
        sys.executable,
        str(root / "tools" / "package_firmware.py"),
        "--mainboard",
        str(firmware_path),
        "--mainboard-version",
        version.encoded_hex,
        "--output",
        str(build_directory / "firmware.bin"),
    ]


def display_path(path: Path, root: Path) -> Path:
    """Uses a compact repository-relative path without rejecting external builds."""

    try:
        return path.relative_to(root)
    except ValueError:
        return path


def write_spiffs_installer(root: Path, build_directory: Path) -> Path:
    """Copies the safe SPIFFS installer beside every successful build image."""

    source = root / "tools" / "install_spiffs.py"
    target = build_directory / "install_spiffs.py"
    if not source.is_file():
        raise ValueError(f"SPIFFS installer source does not exist: {source}")
    shutil.copyfile(source, target)
    target.chmod(target.stat().st_mode | 0o100)
    return target


def discover_mock_adapters(kconfig_path: Path) -> dict[str, str]:
    """Returns CLI names and Kconfig symbols for every specific mock adapter."""

    text = kconfig_path.read_text(encoding="utf-8")
    discovered: dict[str, str] = {}
    for match in MOCK_CONFIG_PATTERN.finditer(text):
        token = match.group(1)
        if token == "ALL":
            continue
        name = token.lower().replace("_", "-")
        discovered[name] = f"CONFIG_Z1_MOCK_{token}_HARDWARE"
    return dict(sorted(discovered.items()))


def load_camera_profiles(path: Path) -> dict[str, set[str]]:
    """Loads and validates short camera names used by each build profile."""

    profiles = json.loads(path.read_text(encoding="utf-8"))
    all_names = set(profiles["all"])
    if not all_names or any(not isinstance(name, str) for name in all_names):
        raise ValueError("camera profile 'all' must contain sensor names")
    result = {name: set(profiles[name]) for name in ("compact", "release")}
    for profile, names in result.items():
        unknown = names - all_names
        if unknown:
            raise ValueError(
                f"camera profile '{profile}' contains unknown sensors: "
                + ", ".join(sorted(unknown))
            )
    result["all"] = all_names
    return result


def select_webui_source(root: Path, alternate: bool) -> Path:
    """Returns a non-empty public or explicitly selected local Web UI tree."""

    directory_name = (
        ALTERNATE_WEBUI_DIRECTORY if alternate else DEFAULT_WEBUI_DIRECTORY
    )
    source = root / directory_name
    if not source.is_dir():
        raise ValueError(f"Web UI source directory does not exist: {source}")
    if not any(path.is_file() for path in source.rglob("*")):
        raise ValueError(f"Web UI source directory contains no files: {source}")
    return source.resolve()


def _atomic_text(path: Path, content: str) -> None:
    """Replaces one generated text file without exposing a partial selection."""

    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def write_build_selection(
    build_directory: Path,
    adapters: Mapping[str, str],
    selected: Set[str],
    *,
    mock_all: bool,
    release: bool = False,
    compact: bool = False,
    community_version: bool = False,
    version: FirmwareVersion | None = None,
    webui_source: str = DEFAULT_WEBUI_DIRECTORY,
    partition_table: str = SPEC_PARTITION_TABLE,
) -> Tuple[Path, Path]:
    """Writes complete Kconfig selection and audit manifest into a build tree."""

    unknown = selected.difference(adapters)
    if unknown:
        raise ValueError(f"unknown mock adapter(s): {', '.join(sorted(unknown))}")
    build_directory.mkdir(parents=True, exist_ok=True)
    if version is None:
        version = load_firmware_version(
            Path(__file__).resolve().parents[1] / "firmware-version.conf"
        )
    lines = ["# Generated by tools/build_firmware.py; do not edit."]
    if compact and not release:
        raise ValueError("--compact requires --release")
    if release and (mock_all or selected):
        raise ValueError("--release requires --live; mock adapters are development-only")
    lines.append("CONFIG_COMPILER_OPTIMIZATION_SIZE=y" if release else "# CONFIG_COMPILER_OPTIMIZATION_SIZE is not set")
    # LOG-012 requires informational application diagnostics in release images.
    # Keep INFO as both the runtime default and compiled maximum while retaining
    # the WARN-only bootloader policy used for size control.
    lines.append("# CONFIG_LOG_DEFAULT_LEVEL_WARN is not set")
    if release:
        lines.append("CONFIG_LOG_DEFAULT_LEVEL_INFO=y")
    lines.append("CONFIG_LOG_DEFAULT_LEVEL=3" if release else "# CONFIG_LOG_DEFAULT_LEVEL is not set")
    if release:
        lines.append("CONFIG_LOG_MAXIMUM_EQUALS_DEFAULT=y")
        lines.append("CONFIG_LOG_MAXIMUM_LEVEL=3")
    lines.append(f'CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="{partition_table}"')
    # Production-safe size reductions are part of every release; compact adds
    # only explicitly experimental profile extensions.
    release_size_flags = release or compact
    lines.append("CONFIG_COMPILER_OPTIMIZATION_ASSERTIONS_SILENT=y" if release_size_flags else "# CONFIG_COMPILER_OPTIMIZATION_ASSERTIONS_SILENT is not set")
    lines.append("CONFIG_COMPILER_OPTIMIZATION_CHECKS_SILENT=y" if release_size_flags else "# CONFIG_COMPILER_OPTIMIZATION_CHECKS_SILENT is not set")
    lines.append("CONFIG_BT_STACK_NO_LOG=y" if release_size_flags else "# CONFIG_BT_STACK_NO_LOG is not set")
    lines.append("CONFIG_BOOTLOADER_LOG_LEVEL_WARN=y" if release_size_flags else "# CONFIG_BOOTLOADER_LOG_LEVEL_WARN is not set")
    # The attached sensor is identified as OV3660. Keep its driver and omit
    # unrelated esp32-camera sensor implementations from compact images.
    camera_profiles = load_camera_profiles(
        Path(__file__).resolve().with_name("camera_profiles.json")
    )
    all_camera_names = camera_profiles["all"]
    selected_camera_names = (
        camera_profiles["compact"] if compact else camera_profiles["release"]
    ) if release else all_camera_names
    for name in sorted(all_camera_names):
        symbol = f"{name}_SUPPORT"
        enabled = (
            name in selected_camera_names
            if release
            else True  # Development builds intentionally enable every listed sensor.
        )
        lines.append(
            f"CONFIG_{symbol}=y" if enabled else f"# CONFIG_{symbol} is not set"
        )
    lines.append(
        f"{GLOBAL_MOCK_CONFIG}=y"
        if mock_all
        else f"# {GLOBAL_MOCK_CONFIG} is not set"
    )
    for name, symbol in sorted(adapters.items()):
        lines.append(f"{symbol}=y" if name in selected else f"# {symbol} is not set")
    config_path = build_directory / "sdkconfig"
    _atomic_text(config_path, "\n".join(lines) + "\n")

    manifest_path = build_directory / "hardware-selection.json"
    manifest = {
        "available_mocks": sorted(adapters),
        "mock_all": mock_all,
        "selected_mocks": sorted(selected),
        "webui_source": webui_source,
        "release": release,
        "compact": compact,
        "firmware_version": version.reported_text(community_version),
        "mainboard_version": version.encoded_hex,
        "configured_community_version": version.community,
        "community_version_suffix": "c" if community_version else "",
        "partition_table": partition_table,
    }
    _atomic_text(manifest_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return config_path, manifest_path


def _mock_names(values: Sequence[str]) -> Set[str]:
    """Normalizes repeated and comma-separated mock adapter arguments."""

    return {
        name.strip().lower()
        for value in values
        for name in value.split(",")
        if name.strip()
    }


def _parser() -> argparse.ArgumentParser:
    """Creates the generic hardware-selection build command parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument(
        "--live", action="store_true", help="disable every mock adapter"
    )
    selection.add_argument(
        "--mock",
        action="append",
        metavar="NAME[,NAME...]",
        help="enable selected adapters; may be repeated",
    )
    selection.add_argument(
        "--mock-all", action="store_true", help="enable every implemented mock"
    )
    parser.add_argument(
        "-B",
        "--build-dir",
        type=Path,
        default=Path("build"),
        help="reusable generated build tree (default: build)",
    )
    parser.add_argument("--flash", action="store_true", help="flash after building")
    parser.add_argument("-p", "--port", help="serial port used with --flash")
    parser.add_argument(
        "--configure-only",
        action="store_true",
        help="write selection files without invoking ESP-IDF",
    )
    parser.add_argument(
        "--release",
        action="store_true",
        help="package a successful build as BUILD_DIR/firmware.bin",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="enable additional size reductions; requires --release",
    )
    version_mode = parser.add_mutually_exclusive_group()
    version_mode.add_argument(
        "--community-version",
        dest="community_version",
        action="store_true",
        default=None,
        help='append "c" even when VERSION_COMMUNITY is false',
    )
    version_mode.add_argument(
        "--strict-version",
        dest="community_version",
        action="store_false",
        help='omit the community marker for an exact legacy-specification build',
    )
    parser.add_argument(
        "--alt_webui",
        "--alt-webui",
        dest="alt_webui",
        action="store_true",
        help="build SPIFFS from ignored local webui-alt instead of webui",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Generates one complete selection and invokes ESP-IDF in its build tree."""

    args = _parser().parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    try:
        version = load_firmware_version(root / "firmware-version.conf")
    except (OSError, ValueError) as error:
        print(f"invalid firmware version configuration: {error}", file=sys.stderr)
        return 2
    community_version = (
        version.community
        if args.community_version is None
        else args.community_version
    )
    adapters = discover_mock_adapters(root / "main" / "Kconfig.projbuild")
    selected = _mock_names(args.mock or [])
    try:
        webui_source = select_webui_source(root, args.alt_webui)
        config, manifest = write_build_selection(
            (root / args.build_dir).resolve(),
            adapters,
            selected,
            mock_all=args.mock_all,
            release=args.release,
            compact=args.compact,
            community_version=community_version,
            version=version,
            webui_source=webui_source.name,
            partition_table=SPEC_PARTITION_TABLE if args.release else DEVELOPMENT_PARTITION_TABLE,
        )
    except ValueError as error:
        print(error, file=sys.stderr)
        print(f"available mocks: {', '.join(adapters) or 'none'}", file=sys.stderr)
        return 2

    print(f"hardware selection: {manifest}")
    if args.configure_only:
        return 0
    idf_export = next(
        (candidate for candidate in (
            Path.home() / "esp/esp-idf/export.sh",
            Path("/opt/esp/esp-idf/export.sh"),
        ) if candidate.exists()),
        None,
    )
    if args.port and not args.flash:
        print("--port requires --flash", file=sys.stderr)
        return 2
    command = [
        "idf.py",
        "-B",
        str(config.parent),
        "-D",
        f"SDKCONFIG={config}",
        "-D",
        f"SDKCONFIG_DEFAULTS={root / 'sdkconfig.defaults'}",
        "-D",
        f"Z1_WEBUI_DIR={webui_source}",
        "-D",
        "Z1_VERSION_COMMUNITY_OVERRIDE="
        + ("ON" if community_version else "OFF"),
    ]

    if args.port:
        command.extend(["-p", args.port])

    command.append("flash" if args.flash else "build")

    if shutil.which("idf.py") is None:
        # ESP-IDF activation scripts commonly define idf.py as a shell
        # function. Resolve that supported environment directly instead of
        # requiring a runnable `idf.py` file in PATH.
        idf_path = os.environ.get("IDF_PATH")
        idf_python = os.environ.get("IDF_PYTHON_ENV_PATH")
        python_candidates = []
        if idf_python:
            python_candidates.append(Path(idf_python) / "bin/python")
        path_python = shutil.which("python3") or shutil.which("python")
        if path_python:
            python_candidates.append(Path(path_python))
        idf_script = Path(idf_path) / "tools/idf.py" if idf_path else None
        selected_python = next(
            (candidate for candidate in python_candidates if candidate.is_file()),
            None,
        )
        if idf_script is not None and idf_script.is_file() and selected_python:
            command[0] = str(selected_python)
            command.insert(1, str(idf_script))
        elif idf_export is not None:
            command = ["bash", "-lc", f"source {idf_export} >/dev/null && exec \"$@\"", "build_firmware", *command]
        else:
            print("idf.py is unavailable; activate ESP-IDF first (IDF_PATH and IDF_PYTHON_ENV_PATH).", file=sys.stderr)
            return 2
    build_result = subprocess.run(command, cwd=root, check=False)
    if build_result.returncode != 0:
        return build_result.returncode

    build_directory = config.parent
    try:
        spiffs_image = build_directory / "spiffs.bin"
        partition_binary = build_directory / "partition_table/partition-table.bin"
        if not spiffs_image.is_file():
            raise ValueError(f"SPIFFS image was not generated: {spiffs_image}")
        if not partition_binary.is_file():
            raise ValueError(f"partition table was not generated: {partition_binary}")
        installer_path = write_spiffs_installer(root, build_directory)
    except (OSError, ValueError) as error:
        print(f"could not generate SPIFFS installer: {error}", file=sys.stderr)
        return 1
    print(f"Generated SPIFFS installer: {display_path(installer_path, root)}")

    if not args.release:
        return 0

    package_path = build_directory / "firmware.bin"
    try:
        firmware_path = application_binary(build_directory)
        package_command = release_package_command(root, build_directory, version)
    except (KeyError, OSError, ValueError, json.JSONDecodeError) as error:
        print(f"could not locate ESP-IDF application binary: {error}", file=sys.stderr)
        return 1

    package_result = subprocess.run(package_command, cwd=root, check=False)
    if package_result.returncode != 0:
        return package_result.returncode

    print()
    print("Release build completed successfully.")
    print()
    print("Built firmware:")
    print(f"  {display_path(firmware_path, root)}")
    print()
    print("Built update package:")
    print(f"  {display_path(package_path, root)}")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
