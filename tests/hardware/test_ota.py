"""Explicitly gated destructive OTA transport checks."""

from __future__ import annotations

import os
from pathlib import Path
import socket
import time

import pytest

from tests.hardware.hil_ota import (
    multipart_upload,
    wait_for_protocol_service_restart,
)
from tests.hardware.hil_file_transfer import (
    FileTransferError,
    download_file,
    upload_file,
)
from tests.hardware.hil_protocol import (
    GENERAL_COMMAND,
    ProtocolClient,
    TcpProtocolClient,
)


def _require_absent_update_package(client: ProtocolClient) -> None:
    """Refuses to overwrite an aggregate package not owned by this test."""

    try:
        download_file(client, "/sd/firmware.bin", verify_md5=False)
    except FileTransferError as error:
        # Controller command errors are line responses and may include CRLF.
        assert str(error).rstrip("\r\n") == (
            "Error: failed to open file [/sd/firmware.bin]!"
        )
        return
    pytest.fail("refusing to overwrite existing /sd/firmware.bin")


def _wait_for_absent_update_package(
    tcp_host: str,
    *,
    timeout_seconds: float = 10.0,
    poll_interval_seconds: float = 0.25,
) -> None:
    """Requires package removal through a fresh stable post-reboot client."""

    deadline = time.monotonic() + timeout_seconds
    last_error: OSError | RuntimeError | None = None
    while time.monotonic() < deadline:
        current = TcpProtocolClient(tcp_host)
        try:
            _require_absent_update_package(current)
            return
        except (OSError, RuntimeError) as error:
            last_error = error
        finally:
            current.close()
        time.sleep(poll_interval_seconds)
    pytest.fail(
        "target did not provide a stable package-removal check after reboot: "
        f"{last_error}"
    )


@pytest.mark.hardware
@pytest.mark.destructive
@pytest.mark.tcp
@pytest.mark.sd
@pytest.mark.requirement("UPD-001")
@pytest.mark.requirement("UPD-002")
@pytest.mark.requirement("UPD-032")
@pytest.mark.requirement("UPD-033")
@pytest.mark.requirement("UPD-034")
def test_aggregate_application_package_can_be_installed(
    tcp_host: str, protocol_client: ProtocolClient
) -> None:
    """Installs an app-only aggregate through TCP when direct HTTP is unavailable."""

    package_name = os.getenv("Z1_HIL_UPDATE_PACKAGE")
    if not package_name:
        pytest.skip("set Z1_HIL_UPDATE_PACKAGE to an app-only aggregate package")
    package_path = Path(package_name)
    if not package_path.is_file():
        pytest.skip(f"aggregate update fixture does not exist: {package_path}")

    _require_absent_update_package(protocol_client)
    upload_file(
        protocol_client,
        "/sd/firmware.bin",
        package_path.read_bytes(),
        block_size=8192,
        timeout_seconds=8.0,
    )
    protocol_client.send(GENERAL_COMMAND, b"upgrade")
    restored = wait_for_protocol_service_restart(
        protocol_client, tcp_host, timeout_seconds=60.0
    )
    restored.close()
    _wait_for_absent_update_package(tcp_host)


@pytest.mark.hardware
@pytest.mark.destructive
@pytest.mark.http
@pytest.mark.requirement("WEBUP-012")
@pytest.mark.requirement("WEBUP-014")
def test_application_image_can_be_installed(
    tcp_host: str, protocol_client: ProtocolClient
) -> None:
    """Installs one complete application image and observes its reboot."""

    image_name = os.getenv("Z1_HIL_OTA_IMAGE")
    if not image_name:
        pytest.skip("set Z1_HIL_OTA_IMAGE to the application image to install")
    image_path = Path(image_name)
    if not image_path.is_file():
        pytest.skip(f"application image fixture does not exist: {image_path}")
    status, body = multipart_upload(
        tcp_host, "/update", image_path.read_bytes(), image_path.name
    )
    assert status == 200
    assert body == b"Firmware upgrade finished. The system will reboot in 2 seconds..."
    wait_for_protocol_service_restart(protocol_client, tcp_host).close()


@pytest.mark.hardware
@pytest.mark.destructive
@pytest.mark.http
@pytest.mark.requirement("WEBUP-020")
@pytest.mark.requirement("WEBUP-022")
def test_web_volume_image_can_be_installed(
    tcp_host: str, protocol_client: ProtocolClient
) -> None:
    image_name = os.getenv("Z1_HIL_SPIFFS_IMAGE")
    if not image_name:
        pytest.skip("set Z1_HIL_SPIFFS_IMAGE to a valid SPIFFS image")
    image_path = Path(image_name)
    if not image_path.is_file():
        pytest.skip(f"SPIFFS image fixture does not exist: {image_path}")
    status, body = multipart_upload(
        tcp_host, "/updateffs", image_path.read_bytes(), image_path.name
    )
    assert status == 200
    assert body == b"UI upgrade finished. The system will reboot in 2 seconds..."
    wait_for_protocol_service_restart(protocol_client, tcp_host).close()


@pytest.mark.hardware
@pytest.mark.destructive
@pytest.mark.http
@pytest.mark.requirement("WEBUP-003")
@pytest.mark.requirement("WEBUP-012")
def test_ota_receive_timeout_finalizes_partial_image(tcp_host: str) -> None:
    image_name = os.getenv("Z1_HIL_OTA_IMAGE")
    if not image_name:
        pytest.skip("set Z1_HIL_OTA_IMAGE to the application image to install")
    image_path = Path(image_name)
    if not image_path.is_file():
        pytest.skip(f"OTA image fixture does not exist: {image_path}")

    image = image_path.read_bytes()
    boundary = "z1-hil-timeout-recovery"
    prefix = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="firmware"; '
        f'filename="{image_path.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("ascii")
    suffix_length = len(f"\r\n--{boundary}--\r\n".encode("ascii"))
    content_length = len(prefix) + len(image) + suffix_length
    headers = (
        "POST /update HTTP/1.1\r\n"
        f"Host: {tcp_host}\r\n"
        f"Content-Type: multipart/form-data; boundary={boundary}\r\n"
        f"Content-Length: {content_length}\r\n"
        "Connection: close\r\n\r\n"
    ).encode("ascii")

    try:
        connection = socket.create_connection((tcp_host, 80), timeout=10.0)
    except OSError as error:
        pytest.skip(f"Makera Z1 HTTP service not detected at {tcp_host}:80: {error}")
    with connection:
        connection.settimeout(180.0)
        initial_image_bytes = min(4096, len(image))
        connection.sendall(headers + prefix + image[:initial_image_bytes])
        # WEBUP-003 treats the first nonpositive receive result as successful
        # input end. The partial image must consequently reach finalization.
        time.sleep(7.0)
        response = bytearray()
        while True:
            block = connection.recv(4096)
            if not block:
                break
            response.extend(block)
            header_end = response.find(b"\r\n\r\n")
            if header_end < 0:
                continue
            headers_received = bytes(response[:header_end]).decode(
                "iso-8859-1"
            )
            content_length = next(
                (
                    int(line.split(":", 1)[1].strip())
                    for line in headers_received.split("\r\n")
                    if line.lower().startswith("content-length:")
                ),
                None,
            )
            if content_length is not None and len(response) >= (
                header_end + 4 + content_length
            ):
                break

    status_line = bytes(response).partition(b"\r\n")[0]
    assert status_line.startswith(b"HTTP/1.1 500 ")
    assert b"OTA finish Failed" in response
