#!/usr/bin/env python3
"""Validate, back up, and install a matching SPIFFS image over USB."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Sequence


PARTITION_NAME = "spiffs"
PARTITION_DATA_TYPE = "1"
PARTITION_SPIFFS_SUBTYPE = "130"
PARTITION_TABLE_OFFSET = 0x8000
PARTITION_TABLE_SIZE = 0xC00
DEFAULT_BAUD = 460800
PARTITION_INFO_FIELDS = (
    "name",
    "type",
    "subtype",
    "offset",
    "size",
    "encrypted",
    "readonly",
)


@dataclass(frozen=True)
class PartitionInfo:
    """The partition properties needed before a write is admitted."""

    name: str
    type: str
    subtype: str
    offset: int
    size: int
    encrypted: bool
    readonly: bool


class InstallerError(RuntimeError):
    """Reports a validation or installation failure without flashing."""


def sha256(path: Path) -> str:
    """Returns a file's SHA-256 digest."""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_partition_info(output: str) -> PartitionInfo:
    """Parses the stable space-separated output produced by parttool."""

    values = output.split()
    if len(values) != len(PARTITION_INFO_FIELDS):
        raise InstallerError(
            "parttool returned an unexpected partition description: " + output
        )
    boolean_values = [value.lower() for value in values[5:]]
    if any(value not in {"true", "false"} for value in boolean_values):
        raise InstallerError(
            "parttool returned invalid boolean partition flags: " + output
        )
    try:
        return PartitionInfo(
            name=values[0],
            type=values[1],
            subtype=values[2],
            offset=int(values[3], 0),
            size=int(values[4], 0),
            encrypted=values[5].lower() == "true",
            readonly=values[6].lower() == "true",
        )
    except ValueError as error:
        raise InstallerError(
            "parttool returned invalid partition information: " + output
        ) from error


def _repository_build_directory() -> Path | None:
    """Returns the generated build directory when this file was copied there."""

    script_directory = Path(__file__).resolve().parent
    if script_directory.name == "tools":
        return None
    return script_directory


def _idf_root_from_parttool(parttool: Path) -> Path:
    """Resolves the ESP-IDF root used by parttool and esptool."""

    return parttool.resolve().parents[2]


def find_parttool(explicit: Path | None) -> Path:
    """Finds ESP-IDF's partition tool without hard-coding one installation."""

    candidates = []
    if explicit is not None:
        candidates.append(explicit.expanduser())
    idf_path = os.environ.get("IDF_PATH")
    if idf_path:
        candidates.append(Path(idf_path) / "components/partition_table/parttool.py")
    candidates.extend(
        Path(candidate) / "components/partition_table/parttool.py"
        for candidate in (
            Path.home() / "esp/esp-idf",
            Path("/opt/esp/idf"),
            Path("/opt/esp/esp-idf"),
        )
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    searched = ", ".join(str(candidate) for candidate in candidates)
    raise InstallerError(
        "ESP-IDF parttool.py was not found. Activate ESP-IDF or use --parttool; "
        f"searched: {searched}"
    )


def _command_environment(parttool: Path) -> dict[str, str]:
    """Provides the IDF_PATH expected by parttool and its esptool child."""

    environment = os.environ.copy()
    environment.setdefault("IDF_PATH", str(_idf_root_from_parttool(parttool)))
    return environment


def _idf_python() -> str:
    """Uses the activated ESP-IDF Python environment when one is available."""

    environment_path = os.environ.get("IDF_PYTHON_ENV_PATH")
    if environment_path:
        candidate = Path(environment_path) / "bin/python"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _run(
    command: Sequence[str],
    *,
    environment: dict[str, str],
    capture_output: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Runs one external tool and turns failures into actionable errors."""

    result = subprocess.run(
        list(command),
        check=False,
        env=environment,
        text=True,
        capture_output=capture_output,
    )
    if result.returncode != 0:
        details = "\n".join(
            text.strip()
            for text in (result.stdout or "", result.stderr or "")
            if text.strip()
        )
        raise InstallerError(
            f"command failed with exit status {result.returncode}: "
            + " ".join(command)
            + (f"\n{details}" if details else "")
        )
    return result


def _parttool_command(
    parttool: Path,
    *,
    port: str | None,
    baud: int,
    operation: Sequence[str],
    partition_table: Path | None = None,
) -> list[str]:
    """Builds a parttool command with either a local or target table source."""

    command = [_idf_python(), str(parttool)]
    if partition_table is not None:
        command.extend(["--partition-table-file", str(partition_table)])
    else:
        if port is None:
            raise InstallerError("a USB --port is required to inspect the target")
        command.extend(["--port", port, "--baud", str(baud)])
    command.extend(operation)
    return command


def query_partition(
    parttool: Path,
    *,
    port: str | None,
    baud: int,
    partition_table: Path | None = None,
) -> PartitionInfo:
    """Reads the SPIFFS entry from a local or target partition table."""

    command = _parttool_command(
        parttool,
        port=port,
        baud=baud,
        partition_table=partition_table,
        operation=[
            "--quiet",
            "get_partition_info",
            "--partition-name",
            PARTITION_NAME,
            "--info",
            *PARTITION_INFO_FIELDS,
        ],
    )
    result = _run(
        command,
        environment=_command_environment(parttool),
        capture_output=True,
    )
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise InstallerError("parttool did not return a SPIFFS partition")
    return parse_partition_info(lines[-1])


def read_target_partition_table(
    parttool: Path, *, port: str, baud: int, output: Path
) -> None:
    """Reads the raw target partition table for an exact build match."""

    esptool = _idf_root_from_parttool(parttool) / "components/esptool_py/esptool/esptool.py"
    if not esptool.is_file():
        raise InstallerError(f"ESP-IDF esptool.py was not found: {esptool}")
    command = [
        _idf_python(),
        str(esptool),
        "--chip",
        "esp32s3",
        "--port",
        port,
        "--baud",
        str(baud),
        "--before",
        "default_reset",
        "--after",
        "hard_reset",
        "read_flash",
        hex(PARTITION_TABLE_OFFSET),
        hex(PARTITION_TABLE_SIZE),
        str(output),
    ]
    _run(command, environment=_command_environment(parttool))
    if output.stat().st_size != PARTITION_TABLE_SIZE:
        raise InstallerError(
            "the target partition table readback has an unexpected size: "
            f"{output.stat().st_size} bytes"
        )


def _validate_local_image(image: Path, expected: PartitionInfo) -> None:
    """Checks the local image before any target erase can occur."""

    if not image.is_file():
        raise InstallerError(f"SPIFFS image does not exist: {image}")
    image_size = image.stat().st_size
    if image_size != expected.size:
        raise InstallerError(
            f"SPIFFS image is {image_size} bytes but the build partition is "
            f"{expected.size} bytes; refusing a partial image"
        )
    if (
        expected.name != PARTITION_NAME
        or expected.type != PARTITION_DATA_TYPE
        or expected.subtype != PARTITION_SPIFFS_SUBTYPE
    ):
        raise InstallerError(
            "the build partition table does not define a data/spiffs partition"
        )
    if expected.encrypted or expected.readonly:
        raise InstallerError("the build SPIFFS partition is encrypted or read-only")


def _validate_target(
    *,
    parttool: Path,
    port: str,
    baud: int,
    expected_table: Path,
    expected: PartitionInfo,
) -> PartitionInfo:
    """Checks the target table and SPIFFS entry before a backup or write."""

    with tempfile.TemporaryDirectory(prefix="z1-spiffs-table-") as directory:
        target_table = Path(directory) / "partition-table.bin"
        print("Reading and validating the target partition table before any write...")
        read_target_partition_table(
            parttool, port=port, baud=baud, output=target_table
        )
        local_hash = sha256(expected_table)
        target_hash = sha256(target_table)
        if target_hash != local_hash:
            raise InstallerError(
                "target partition table does not match the build; "
                f"expected SHA-256 {local_hash}, got {target_hash}"
            )
    target = query_partition(parttool, port=port, baud=baud)
    if target != expected:
        raise InstallerError(
            "target SPIFFS partition does not match the build: "
            f"expected {expected}, got {target}"
        )
    return target


def _backup_partition(
    *,
    parttool: Path,
    port: str,
    baud: int,
    partition: PartitionInfo,
    backup: Path,
    overwrite: bool,
) -> None:
    """Reads the complete current SPIFFS partition before it can be erased."""

    if backup.exists() and not overwrite:
        raise InstallerError(
            f"backup already exists: {backup}; choose another --backup path or "
            "pass --overwrite-backup"
        )
    backup.parent.mkdir(parents=True, exist_ok=True)
    print(f"Creating SPIFFS backup before any write: {backup}")
    _run(
        _parttool_command(
            parttool,
            port=port,
            baud=baud,
            operation=[
                "read_partition",
                "--partition-name",
                PARTITION_NAME,
                "--output",
                str(backup),
            ],
        ),
        environment=_command_environment(parttool),
    )
    if backup.stat().st_size != partition.size:
        raise InstallerError(
            f"SPIFFS backup has size {backup.stat().st_size}, expected "
            f"{partition.size}; refusing to continue"
        )
    print(f"SPIFFS backup complete ({partition.size} bytes, SHA-256 {sha256(backup)})")


def _write_and_verify(
    *,
    parttool: Path,
    port: str,
    baud: int,
    image: Path,
    partition: PartitionInfo,
) -> None:
    """Writes by partition name and verifies the complete partition readback."""

    print(
        f"Writing {image} to {PARTITION_NAME} at 0x{partition.offset:x}; "
        "the ESP32 will reset after the operation"
    )
    _run(
        _parttool_command(
            parttool,
            port=port,
            baud=baud,
            operation=[
                "write_partition",
                "--partition-name",
                PARTITION_NAME,
                "--input",
                str(image),
            ],
        ),
        environment=_command_environment(parttool),
    )
    with tempfile.TemporaryDirectory(prefix="z1-spiffs-readback-") as directory:
        readback = Path(directory) / "spiffs.bin"
        print("Reading the SPIFFS partition back for verification...")
        _run(
            _parttool_command(
                parttool,
                port=port,
                baud=baud,
                operation=[
                    "read_partition",
                    "--partition-name",
                    PARTITION_NAME,
                    "--output",
                    str(readback),
                ],
            ),
            environment=_command_environment(parttool),
        )
        if readback.stat().st_size != partition.size:
            raise InstallerError("SPIFFS readback has an unexpected size")
        expected_hash = sha256(image)
        actual_hash = sha256(readback)
        if actual_hash != expected_hash:
            raise InstallerError(
                "SPIFFS readback verification failed: "
                f"expected SHA-256 {expected_hash}, got {actual_hash}"
            )
    print(f"SPIFFS installation verified (SHA-256 {expected_hash})")


def _default_build_directory() -> Path:
    """Returns the generated build directory or reports source-tool usage."""

    generated = _repository_build_directory()
    if generated is None:
        raise InstallerError(
            "--build-dir is required when running tools/install_spiffs.py directly"
        )
    return generated


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-dir",
        type=Path,
        help="build directory containing spiffs.bin and partition_table/partition-table.bin",
    )
    parser.add_argument("--image", type=Path, help="SPIFFS image; defaults to BUILD_DIR/spiffs.bin")
    parser.add_argument(
        "--backup",
        type=Path,
        help="backup path; defaults to BUILD_DIR/spiffs-backup.bin",
    )
    parser.add_argument("--port", required=True, help="ESP32-S3 USB serial device")
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    parser.add_argument("--parttool", type=Path, help="explicit ESP-IDF parttool.py path")
    parser.add_argument(
        "--write",
        action="store_true",
        help="create the backup and write the image after validation",
    )
    parser.add_argument(
        "--overwrite-backup",
        action="store_true",
        help="replace an existing backup only after validation succeeds",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Validates first, then optionally backs up and installs the SPIFFS image."""

    args = _parser().parse_args(argv)
    try:
        build_directory = (
            args.build_dir.expanduser().resolve()
            if args.build_dir is not None
            else _default_build_directory()
        )
        image = (
            args.image.expanduser().resolve()
            if args.image is not None
            else build_directory / "spiffs.bin"
        )
        expected_table = build_directory / "partition_table/partition-table.bin"
        backup = (
            args.backup.expanduser().resolve()
            if args.backup is not None
            else build_directory / "spiffs-backup.bin"
        )
        if not expected_table.is_file():
            raise InstallerError(f"build partition table does not exist: {expected_table}")
        if backup == image:
            raise InstallerError("--backup must not overwrite the SPIFFS image")
        parttool = find_parttool(args.parttool)
        expected = query_partition(
            parttool,
            port=None,
            baud=args.baud,
            partition_table=expected_table,
        )
        _validate_local_image(image, expected)
        target = _validate_target(
            parttool=parttool,
            port=args.port,
            baud=args.baud,
            expected_table=expected_table,
            expected=expected,
        )
        print(
            f"Validated matching SPIFFS partition: offset 0x{target.offset:x}, "
            f"size {target.size} bytes"
        )
        if not args.write:
            print("Validation succeeded; no write requested and no backup was created.")
            return 0
        _backup_partition(
            parttool=parttool,
            port=args.port,
            baud=args.baud,
            partition=target,
            backup=backup,
            overwrite=args.overwrite_backup,
        )
        _write_and_verify(
            parttool=parttool,
            port=args.port,
            baud=args.baud,
            image=image,
            partition=target,
        )
        return 0
    except (InstallerError, OSError) as error:
        print(f"SPIFFS installation aborted: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
