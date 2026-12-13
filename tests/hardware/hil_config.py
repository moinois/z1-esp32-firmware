"""Loads one local, non-executable configuration file for Z1 HIL."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shlex
import socket
from typing import MutableMapping

from tools.firmware_version import load_firmware_version


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_HIL_CONFIG = REPOSITORY_ROOT / "hil-config.env"

CONFIGURABLE_KEYS = frozenset(
    {
        "Z1_HIL_AP",
        "Z1_HIL_BLE",
        "Z1_HIL_BLE_ADDRESS",
        "Z1_HIL_CAMERA",
        "Z1_HIL_CAN",
        "Z1_HIL_COMMUNITY_VERSION",
        "Z1_HIL_CONNECTED_AXES",
        "Z1_HIL_CONTROLLER",
        "Z1_HIL_CONTROLLER_VERSION",
        "Z1_HIL_HOST",
        "Z1_HIL_INTERFACE_HOSTNAME",
        "Z1_HIL_LARGE_UPLOAD_BYTES",
        "Z1_HIL_MACHINE_NAME",
        "Z1_HIL_MOCK_CAMERA",
        "Z1_HIL_MOCK_CONTROLLER",
        "Z1_HIL_MOCK_NETWORK",
        "Z1_HIL_MOCK_NVS",
        "Z1_HIL_MOCK_SD",
        "Z1_HIL_OTA_IMAGE",
        "Z1_HIL_PLAY_LINE_COUNT",
        "Z1_HIL_PREVIEW_FILE",
        "Z1_HIL_SD",
        "Z1_HIL_SERIAL",
        "Z1_HIL_SPIFFS_IMAGE",
        "Z1_HIL_STATIC_ASSET",
        "Z1_HIL_STATIC_ASSET_TIMEOUT",
        "Z1_HIL_TRANSPORT",
        "Z1_HIL_UPDATE_PACKAGE",
        "Z1_HIL_USB",
        "Z1_HIL_USB_RESET",
        "Z1_HIL_WIFI_PASSWORD",
        "Z1_HIL_WIFI_OBSERVER_HOST",
        "Z1_HIL_WIFI_SSID",
    }
)

INVOCATION_ONLY_KEYS = frozenset(
    {
        "Z1_ALLOW_DESTRUCTIVE",
        "Z1_ALLOW_MOTION",
        "Z1_ALLOW_MUTATION",
        "Z1_RUN_LARGE_FILE_UPLOAD",
    }
)

_KEY_PATTERN = re.compile(r"[A-Z][A-Z0-9_]*\Z")


@dataclass(frozen=True)
class HilConfigResult:
    """Records what a configuration file supplied without exposing values."""

    path: Path
    found: bool
    loaded_keys: tuple[str, ...]
    overridden_keys: tuple[str, ...]


def resolve_target_ipv4(host: str) -> str:
    """Resolves one configured target once so a HIL run has a stable endpoint."""

    try:
        socket.inet_aton(host)
        return host
    except OSError:
        pass
    try:
        return socket.gethostbyname(host)
    except socket.gaierror as error:
        raise ValueError(f"cannot resolve HIL target {host!r}: {error}") from error


def expected_firmware_version_text(
    environment: MutableMapping[str, str] | None = None,
) -> str:
    """Returns the exact installed-profile identity expected by HIL."""

    target_environment = os.environ if environment is None else environment
    configured = load_firmware_version(REPOSITORY_ROOT / "firmware-version.conf")
    profile = target_environment.get("Z1_HIL_COMMUNITY_VERSION")
    if profile not in {None, "0", "1"}:
        raise ValueError("Z1_HIL_COMMUNITY_VERSION must be 0 or 1")
    return configured.reported_text(
        community=configured.community if profile is None else profile == "1"
    )


def native_usb_fixture_enabled(
    environment: MutableMapping[str, str] | None = None,
) -> bool:
    """Returns whether native USB belongs to the selected HIL target."""

    target_environment = os.environ if environment is None else environment
    declared = target_environment.get("Z1_HIL_USB")
    if declared not in {None, "0", "1"}:
        raise ValueError("Z1_HIL_USB must be 0 or 1")
    if declared is not None:
        return declared == "1"
    if target_environment.get("Z1_HIL_TRANSPORT", "auto").lower() == "usb":
        return True
    return not bool(target_environment.get("Z1_HIL_HOST"))


def _parse_value(raw: str, *, path: Path, line_number: int) -> str:
    """Parses a shell-like value without executing or expanding anything."""

    try:
        values = shlex.split(raw, comments=False, posix=True)
    except ValueError as error:
        raise ValueError(f"{path}:{line_number}: invalid quoted value: {error}") from error
    if not values:
        return ""
    if len(values) != 1:
        raise ValueError(
            f"{path}:{line_number}: values containing whitespace must be quoted"
        )
    return values[0]


def parse_hil_config(path: Path) -> dict[str, str]:
    """Parses supported ``KEY=VALUE`` entries from one HIL config file."""

    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, raw_value = line.partition("=")
        key = key.strip()
        if not separator or not _KEY_PATTERN.fullmatch(key):
            raise ValueError(
                f"{path}:{line_number}: expected an uppercase KEY=VALUE entry"
            )
        if key in INVOCATION_ONLY_KEYS:
            raise ValueError(
                f"{path}:{line_number}: {key} is a per-run safety permission "
                "and cannot be persisted"
            )
        if key not in CONFIGURABLE_KEYS:
            raise ValueError(f"{path}:{line_number}: unsupported HIL setting {key}")
        if key in values:
            raise ValueError(f"{path}:{line_number}: duplicate HIL setting {key}")
        values[key] = _parse_value(
            raw_value.strip(), path=path, line_number=line_number
        )
    return values


def load_hil_environment(
    path: Path | None = None,
    *,
    environment: MutableMapping[str, str] | None = None,
) -> HilConfigResult:
    """Loads local HIL settings while preserving explicit process overrides."""

    target_environment = os.environ if environment is None else environment
    selected = path
    explicit_path = selected is not None
    if selected is None:
        configured = target_environment.get("Z1_HIL_CONFIG")
        if configured:
            selected = Path(configured).expanduser()
            explicit_path = True
        else:
            selected = DEFAULT_HIL_CONFIG
    selected = selected.resolve()
    if not selected.exists():
        if explicit_path:
            raise FileNotFoundError(f"HIL configuration does not exist: {selected}")
        return HilConfigResult(selected, False, (), ())
    if not selected.is_file():
        raise ValueError(f"HIL configuration is not a regular file: {selected}")

    loaded: list[str] = []
    overridden: list[str] = []
    for key, value in parse_hil_config(selected).items():
        if key in target_environment:
            overridden.append(key)
            continue
        target_environment[key] = value
        loaded.append(key)
    return HilConfigResult(
        selected,
        True,
        tuple(sorted(loaded)),
        tuple(sorted(overridden)),
    )
