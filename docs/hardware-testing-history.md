# HIL evidence history

This append-only-style archive preserves chronological investigations, intermediate
failures, superseded results, and report references formerly kept in the current
HIL guide. For current fixture coverage and execution instructions, use
[hardware-testing.md](hardware-testing.md).

# Hardware-in-the-loop testing

The HIL suite validates target integrations that host tests and target builds
cannot prove. Hardware absence is reported as `SKIP`; it is never treated as a
pass or as requirement conformance.

## Safety model

| Marker | Default | Purpose |
|---|---|---|
| `readonly` | Runs when its fixture is detected | Enumeration, status, queries, and observation |
| `mutating` | Requires `Z1_ALLOW_MUTATION=1` | Recoverable filesystem, NVS, and connection changes |
| `destructive` | Requires `Z1_ALLOW_DESTRUCTIVE=1` | OTA, firmware replacement, erase, and factory operations |

Detecting a device grants permission only for read-only tests. The suite does
not flash firmware automatically. Mutating tests must use unique temporary
resources and clean them up. Destructive tests must document recovery before
they are enabled.

## Installation and execution

```sh
python3 -m pip install -r requirements-hil.txt
python3 -m pytest tests/hardware
python3 -m pytest tests/hardware -m usb
python3 -m pytest tests/hardware -m "tcp or sd"
Z1_ALLOW_MUTATION=1 python3 -m pytest tests/hardware -m mutating
Z1_ALLOW_DESTRUCTIVE=1 python3 -m pytest tests/hardware -m destructive
Z1_HIL_HOST=192.168.8.119 Z1_ALLOW_DESTRUCTIVE=1 \
  Z1_HIL_OTA_IMAGE=build/mainboard_firmware.bin \
  python3 -m pytest tests/hardware/test_ota.py
```

`pytest-timeout` applies a ten-minute per-test safety limit. Individual transport
deadlines remain the primary assertions; the outer limit prevents a lost host
USB handle or fixture deadlock from blocking an unattended HIL run forever.

| Variable | Meaning | Default |
|---|---|---|
| `Z1_HIL_HOST` | Target IPv4 address for TCP/HTTP tests; when unset, the station address is read from UDP discovery on port 3333 | unset (automatic discovery) |
| `Z1_HIL_SERIAL` | Diagnostic serial device | uniquely detected USB modem |
| `Z1_HIL_SD` | Declares that a physical SD reader and card are installed | disabled |
| `Z1_HIL_MOCK_SD` | Declares that the flashed firmware uses the mock SD profile | disabled |
| `Z1_HIL_CAMERA` | Declares that a physical camera is installed | disabled |
| `Z1_HIL_MOCK_CAMERA` | Declares that the flashed firmware uses the deterministic camera mock | disabled |
| `Z1_HIL_MOCK_CONTROLLER` | Declares that the flashed firmware uses the deterministic controller-channel mock | disabled |
| `Z1_ALLOW_MUTATION` | Enables recoverable persistent changes when `1` | disabled |
| `Z1_ALLOW_DESTRUCTIVE` | Enables destructive operations when `1` | disabled |
| `Z1_HIL_OTA_IMAGE` | Valid raw ESP-IDF application image for destructive OTA HIL | unset |
| `Z1_HIL_SPIFFS_IMAGE` | Valid SPIFFS image for destructive `/updateffs` HIL | unset |
| `Z1_HIL_WIFI_SSID` | Recovery-safe network used by mutating Wi-Fi HIL | unset |
| `Z1_HIL_PREVIEW_FILE` | Existing read-only AVI below `/sd/videos` used for physical preview playback | unset |
| `Z1_HIL_WIFI_PASSWORD` | Password paired with `Z1_HIL_WIFI_SSID` | unset |
| `Z1_HIL_USB_RESET` | Permits recoverable native USB reset and re-enumeration | disabled |
| `Z1_HIL_CONTROLLER` | Declares an attached controller fixture | disabled |
| `Z1_HIL_CAN` | Declares an attached CAN fixture | disabled |
| `Z1_HIL_BLE` | Declares an available BLE scanner | disabled |
| `Z1_HIL_MACHINE_NAME` | Exact configured machine name for BLE identity verification | unset |
| `Z1_HIL_BLE_ADDRESS` | Platform-specific Bleak address for an explicitly bound target | unset |
| `Z1_HIL_WIFI_SSID` | Test-network SSID used by mutating BLUFI provisioning | unset |
| `Z1_HIL_WIFI_PASSWORD` | Test-network password; an empty value is valid | unset |

UDP discovery listeners enable address and port reuse where the host supports
it. This allows HIL to observe port-3333 announcements while MakeraStudio is
running, without terminating or otherwise interfering with that client.

BLE reset recovery uses `Z1_HIL_SERIAL` when a diagnostic UART fixture exists.
On native-USB-only hardware it instead uses the valid `Z1_HIL_OTA_IMAGE` as a
destructive same-image reboot fixture and requires BLE disconnect, USB
disappearance/re-enumeration, and renewed advertising before passing.

Camera availability is detected through a valid `POST /api/camera/resolution`
request. The exact controlled sensor-unavailable response marks camera-dependent
HIL as skipped. Physical-image conformance additionally requires
`Z1_HIL_CAMERA=1`; the deterministic mock instead requires
`Z1_HIL_MOCK_CAMERA=1`, so the two evidence classes cannot be confused.

BLE HIL uses the host adapter through Bleak. With `Z1_HIL_BLE=1`, absence of
an `MK_`-prefixed machine-name advertisement is a failure rather than a fixture
skip. Set `Z1_HIL_MACHINE_NAME` to additionally require the exact name after
the normative 23-byte truncation. Set `Z1_HIL_BLE_ADDRESS` as well when multiple
Z1 units are advertising; the configured platform-specific Bleak address must
then match in addition to the name. The read-only baseline validates the
conditional BWF-002 service-UUID advertisement rule, service UUID `0xffff`, characteristics
`0xff01` and `0xff02`, their write/notify properties, and the fixed outgoing
read value. Encrypted provisioning remains gated until this baseline passes.
On macOS, the terminal/Codex Python process must also be allowed under System
Settings, Privacy & Security, Bluetooth. A CoreBluetooth unavailable or
unauthorized result is a fixture skip rather than product evidence.
The initial declared-adapter run on 2026-07-27 exposed an invalid service-UUID
argument in the target advertising configuration. After correcting the ESP-IDF
128-bit input representation for advertised UUID `0xffff`, a freshly flashed
build logged `Advertising started as BLUFI_DEVICE`; both advertisement/service
discovery and the standard GATT schema/fixed-read checks passed physically.
This is retained as historical evidence for the superseded fixed-name build,
not as validation of the current machine-named advertising contract.
The expanded read-only fixture also verifies advertising recovery after a
disconnect, three complete connection/read/disconnection cycles, notification
subscription, a response-bearing invalid-envelope write, and continued GATT
health after that rejected protocol input.
The wire-level fixture additionally checks exact version and status responses,
Wi-Fi-list record encoding, ignored unknown controls, deterministic negotiation
errors, Diffie-Hellman negotiation, salted MD5 key derivation, AES-CFB128,
CRC-16, and encrypted fragmented Wi-Fi-list delivery. These checks are
read-only because they do not stage credentials or request station changes.

The separately gated provisioning test requires `Z1_ALLOW_MUTATION=1`,
`Z1_HIL_WIFI_SSID`, `Z1_HIL_WIFI_PASSWORD`, and `Z1_HIL_HOST`. It negotiates a
fresh secure BLUFI session, sends encrypted SSID and password frames, requests
association, and waits up to 30 seconds for Wi-Fi diagnostics at the declared
host. Use only credentials that keep the board reachable from the test host.
The gated test passed physically on 2026-07-30 using the board's existing test
network: encrypted credential delivery and the connect request completed, and
the diagnostics endpoint returned connected at the expected IPv4 address.
Credentials are intentionally absent from reports and documentation.

Two robustness fixtures are also available. Declaring `Z1_HIL_HOST` adds eight
concurrent Wi-Fi-diagnostics requests while an encrypted BLE status exchange is
in flight. Declaring `Z1_HIL_SERIAL` together with `Z1_ALLOW_MUTATION=1` resets
the target during an active GATT connection, requires a disconnect callback,
and then requires the `MK_`-prefixed device to resume advertising after boot. Both cases
passed physically on 2026-07-30; the reset case observed the disconnect and
rediscovered the then-current fixed-name advertisement after the target booted.

Additional read-only negative-wire fixtures exercise sequence rejection with a
correct retry in the same connection, acknowledgement-before-product-response
ordering, and the exact checksum-error report. All three passed physically on
2026-07-30. The same run rechecked GATT discovery, minimum MTU/write capacity,
and the fixed outgoing read.

The updated machine-name advertising build was flashed and exercised on
2026-08-08. The fixture found the exact MAC-derived
`MK_Makera_Z1_0274` name, observed the BWF-002 service entry appropriate for
that suffix length, and passed all 14 available read-only identity, GATT,
lifecycle, error, negotiation, encryption, and fragmentation cases. The
separately gated BLE/HTTP concurrency case was skipped in that isolated run.
The mutating COM-reset fixture also passed and rediscovered the same name after
boot; serial diagnostics contained no fatal startup records.

The read-only suite also exercises repeated native USB requests, recovery after
unframed USB noise, bytewise fragmented TCP input, the four-client TCP limit,
four-client concurrency, six consecutive four-client capacity waves,
simultaneous USB/TCP commands, WLAN scanning, runtime
and serial-number reads, monotonic Wi-Fi diagnostics, concurrent HTTP requests,
bounded TCP-service recovery after a physical station scan, simultaneous
USB/TCP requests, and recovery after an interrupted multipart request. Persistent Wi-Fi changes,
USB reset, application OTA, and SPIFFS replacement remain separately gated.

The combined mock HIL run on 2026-07-30 initially exposed an internal-memory
limit after mixed HTTP, controller, SD, and TCP traffic. The fourth 8192-byte
TCP client task could not be created with only about 19--22 KiB of internal heap
free. TCP client stacks now use PSRAM through the ESP-IDF capability-aware task
API, retain their task control blocks in internal RAM, and fall back to internal
stack allocation when external allocation is unavailable. The complete
60-test HIL run then passed all 26 executable cases without a reset before TCP
stress; six additional four-client waves also passed and returned the active
count to zero after every wave.

With a diagnostic COM adapter, the mutating diagnostic test pulses reset using
DTR/RTS, captures 20 seconds at 115200 baud, requires both the ESP32 boot banner
and application startup output, rejects panic/watchdog/stack/assert/abort
signatures, and saves the raw evidence as `build/hil-diagnostic-boot.log`.
The first physical run on 2026-07-27 captured 13,021 bytes and passed: ESP-ROM,
the application `MAIN` startup, the expected unsupported-camera diagnostic,
Wi-Fi association/address acquisition, and OTA validation were present, with
none of the forbidden fatal signatures.

Native USB is detected by VID `0x303a` and PID `0x4002`. TCP detection opens a
connection to port 2222. SD behavior may be exercised through either transport.
Physical storage requires `Z1_HIL_SD=1`; the explicit mock target profile uses
`Z1_HIL_MOCK_SD=1`. Neither declaration is inferred from a successful empty
directory response.

### Mock SD target profile

The SD mock validates the complete FAT, VFS, POSIX, path-normalization, and
public-command stack without a physical reader. It allocates a fresh 512 KiB
block device in PSRAM on every boot and mounts it at `/sd`. It is deliberately
volatile and emits a prominent `TEST BUILD` diagnostic. The generic builder
discovers available mock switches from Kconfig and supports any combination in
the standard reusable `build/` tree:

```sh
export ESP_IDF_DIR="${ESP_IDF_DIR:-$HOME/.espressif/v5.4.4/esp-idf}"
source "$ESP_IDF_DIR/export.sh"
python3 tools/build_firmware.py --mock sd
python3 tools/build_firmware.py --mock camera
python3 tools/build_firmware.py --mock controller
python3 tools/build_firmware.py --mock camera,controller,sd
python3 tools/build_firmware.py --mock-all
python3 tools/build_firmware.py --mock sd --flash -p /dev/cu.usbmodem...
Z1_HIL_MOCK_SD=1 Z1_HIL_HOST=192.168.8.119 Z1_ALLOW_MUTATION=1 \
  python3 -m pytest tests/hardware/test_sd_storage.py
```

`CONFIG_Z1_MOCK_ALL_HARDWARE` selects every implemented mock adapter;
`CONFIG_Z1_MOCK_SD_HARDWARE` selects only SD, and
`CONFIG_Z1_MOCK_CAMERA_HARDWARE` and `CONFIG_Z1_MOCK_CONTROLLER_HARDWARE`
select the camera and controller channel independently. The SD capacity and
mandatory post-allocation PSRAM reserve are independently configurable. No
mock switch is enabled in `sdkconfig.defaults`. Every invocation explicitly enables
or disables all discovered adapters and records the effective choice in
`build/hardware-selection.json`, preventing stale selections when the build
directory is reused. `--live` creates an explicit all-live selection.

The 2026-08-01 mock-SD endurance run completed 20 upload/download/MD5/rename/
download/delete cycles with varied 1--4 KiB payloads through native USB. The
same build also retained both values from simultaneous USB and TCP
`config-set` requests. `ConfigurationFileStore` serializes the complete
read-modify-temporary-write-rename transaction because both transports share
`config.tmp`.

Runtime mutation across transports exposed a target-specific constraint:
executing NVS commands directly on a PSRAM-backed TCP client stack reset the
connection when flash access suspended the external-memory cache. TCP
`sn-get`, `sn-set`, `sys-time`, and `clearftm` are therefore dispatched through
one internal-stack worker. On-target validation then passed exact TCP
`clearftm` acknowledgement, USB observation of the erased value,
controller-mock recreation with `mock-time`, and identical TCP/USB readback.
The four-client capacity response and six repeated four-client reuse waves
also passed, proving that the safety fix did not reduce the normative TCP
capacity. Reports are retained as `build/hil-mock-runtime-config-endurance.json`,
`build/hil-tcp-nvs-worker.json`, and `build/hil-tcp-hybrid-capacity.json`.

A later aggregate run exposed cumulative connection-task exhaustion: after
many short TCP sessions, new TCP connections were permanently reset and HTTP
stopped responding while native USB remained healthy and the target had not
rebooted. Each connection previously created a PSRAM-stack task and invoked
ESP-IDF's resource-intensive `vTaskDeleteWithCaps` self-delete path. The target
now creates four permanent PSRAM-stack workers, one per normative client slot,
and dispatches accepted sockets through one-entry slot queues. This preserves
the exact four-client limit, per-connection generation identity, ownership
cleanup, and PSRAM/NVS separation without allocating FreeRTOS tasks per socket.
Target HIL passed 20 four-client waves (80 sessions), fifth-client rejection,
fragmentation, UDP `tcp-full` transitions, subsequent HTTP static assets, and a
mutating configuration request. The report is
`build/hil-tcp-permanent-workers.json`.

The final all-mock regression then completed all 94 collected cases in 1312.56
seconds: 66 PASS, 27 capability/safety SKIP, with no FAIL. The historical
`config.default`/8.3 XFAIL is no longer valid against the current SD-009
long-filename policy and must not be used for current conformance results. This
single run includes the 20-cycle
mock-SD endurance case, latched storage faults, controller and camera mocks,
80-session TCP churn, USB/TCP/UDP/HTTP concurrency, WLAN scan recovery, web UI,
and mutating configuration/storage paths. The retained report is
`build/hil-all-mock-final.json`.

The controller mock also supports `mock-transfer-timeout firmware` and
`mock-transfer-cancel firmware`. Timeout injection schedules an unused firmware
family operation after 5.2 seconds instead of sleeping in the UART callback;
this exercises LPCFW-006 and then proves that ordinary controller routing is
enabled again. Controller cancel preserves `/lpc1768.bin`, and a normal retry
still consumes it. `mock-command sn-get`, `mock-command M951`, and
`mock-command M952` inject controller-origin commands and publish `CMD:<name>:OK`
only after their framed mainboard reply returns through the mock channel. HIL
also holds a TCP upload open while completing controller `sn-get`, demonstrating
that host file ownership does not stall UART command processing. Reports are
retained as `build/hil-mock-controller-faults-final.json` and
`build/hil-mock-controller-concurrency.json`.

Mock-SD fault control is available only when the SD mock is selected:
`mock-sd fail-read`, `fail-write`, and `fail-sync` latch their respective block
device errors until `mock-sd clear`; `unmount`, `mount`, and `status` exercise
the complete VFS/FatFS lifecycle. A live build replies `mock-sd unavailable in
live build` and cannot enable these callbacks. The latched behavior is
intentional because a single sector error can be consumed by FatFS metadata or
cache activity before the public operation under test reaches its payload.

Network fault control is available only when the network mock is selected with
`--mock network` (or as one item in a comma-separated mock selection). The
native USB commands `mock-net fail-tcp-temporary`, `fail-tcp-permanent`,
`fail-discovery-open`, and `fail-discovery-send` arm one deterministic socket
boundary failure; `status` and `clear` inspect or cancel it. Run the target
checks with `Z1_HIL_MOCK_NETWORK=1 Z1_ALLOW_MUTATION=1`. They verify whole-frame
TCP retry, isolation and recovery after a permanent send error, discovery
socket recreation, and resumed periodic UDP output. Live builds expose the
command only to report that the test adapter is unavailable.

The native-USB/network run on 2026-08-09 passed all four injected cases:
temporary TCP send retry retained the complete response, permanent failure
closed only its affected session and allowed an immediate successor, and both
UDP socket-open and send failures were consumed before periodic discovery
resumed. The fixture initially filtered the correct `0x83` text response as if
it were `0xa3`; that test-only packet-type error was corrected before retaining
the passing report as `build/hil-network-fault-usb-fixed.json`.

The 2026-08-01 HIL run verified unmounted access from USB and TCP, ENODEV
diagnostic selection before any host-directory VFS fallback, rejected upload,
fresh remount and transfer recovery, deterministic 16 KiB read failure,
failed FAT write and sync operations, cleanup, reformat, and successful reuse.
The report is retained as `build/hil-mock-sd-faults.json`.

A combined regression on 2026-08-01 exercised an older timer-based HFT-022
implementation and taught the HIL driver to tolerate a retry while completing
the final block. The 2026-08-19 clarification replaced that timer with combined
10 ms receive-cycle accounting, so the old retry timing is retained only as
historical evidence. Duplicate delivery remains safe through sequence handling.
The earlier report is `build/hil-mock-sd-retry-fix.json`; refreshed timing HIL
is pending.

The all-mock camera profile was target-built and OTA-installed on 2026-08-01.
HIL completed five resolution changes spanning frame-size values 1 through 15;
each cycle opened `/ws_video`, received three exact deterministic JPEG frames,
sent `stop_stream`, disconnected, and verified TCP recovery. A second-client
test retained two simultaneous WebSockets, observed exact `vlive` preemption
JSON on the former owner after any already-queued JPEGs, streamed from the new
owner while HTTP Wi-Fi diagnostics and TCP `sys-time` ran concurrently, then
closed both sockets and admitted a successor stream. The report is retained as
`build/hil-mock-camera-lifecycle-final.json`. This is simulator evidence, not
physical sensor conformance.

Recording cannot yet be positively exercised even with both mocks enabled.
At the time of this historical run, REC-001 generated
`/sd/videos/session-YYYYMMDD_HHMMSS.avi` while the then-current SD-009 disabled
long-file-name support. The updated SD-009 now requires names through 255
characters and removes that specification conflict. The recording task also
did not create `/videos`. That run remains historical evidence; the former
normative filename conflict is no longer a current blocker and the recording
case should be rerun against a firmware built from the revised defaults.

The camera mock follows the same initialization, configuration, resolution,
capture, recording, WebSocket streaming, and OTA-deinitialization surface as
the physical adapter. It emits the deterministic JPEG marker sequence
`ff d8 ff d9`; this validates framing and routing but is not image-quality,
sensor, pin, timing, or electrical conformance. Declare the flashed selection
with `Z1_HIL_MOCK_CAMERA=1` to enable its positive streaming HIL check.

The controller mock implements the same byte channel as the physical UART
adapter. It decodes frames with the production controller stream policy and
returns deterministic version, idle-status, and diagnostic frames for the
periodic `?` and `diagnose` requests. This exercises scheduling, framing,
snapshot retention, RSSI diagnostic aggregation, and TCP reply routing. Declare
the flashed selection with `Z1_HIL_MOCK_CONTROLLER=1` to enable the positive
HIL check. It does not validate UART pins, baud rate, electrical behavior,
or controller timing. The controller-originated firmware, configuration, and
factory-transfer handshakes are covered separately with mock SD.

The combined camera/controller/SD mock profile was built and flashed on
2026-07-30. Controller HIL passed for deterministic idle status, diagnostic
data with runtime RSSI aggregation, and the composed controller/mainboard
version response through TCP. The camera WebSocket fixture also passed again
on the same image, confirming that the independently selected mocks coexist.

The mutation-gated SD suite includes a native-USB upload/download round trip,
MD5 verification, cache-preserving rename and delete, traversal confinement,
and exact `gcodes` token mapping. These transfers require the board's native
`USB` connector because ownership must remain on one transport for the complete
multi-frame exchange. Tests clean up their unique files and directories even
after an assertion failure.

Create an empty logical `/serial.log` to opt into a second diagnostic copy while
UART remains active. The firmware never creates this sentinel automatically,
flushes each accepted record, and stops before the file would exceed 384 KiB.
It neither truncates old evidence nor changes the rotating normative log. The
mock copy is useful for USB-only failures but disappears with the entire PSRAM
volume after a full target reset. The SD suite creates, reads, and removes this
sentinel in its diagnostic-mirror test.

## Requirement evidence

Tests carry `requirement` markers. Write a machine-readable report with:

```sh
python3 -m pytest tests/hardware --hil-report build/hil-results.json
```

- `PASS`: the physical check ran and passed;
- `FAIL`: the fixture was present but observed behavior was wrong;
- `SKIP`: a dependency, permission, or fixture was unavailable.

Only a reviewed `PASS` may be recorded as physical evidence in
`docs/requirements.md`. A skipped or merely collected test leaves the existing
verification gap unchanged.

The reviewed 2026-07-26 runs against the freshly flashed build passed TCP
listener acceptance, framed read-only TCP and USB `ftype` round trips, and native
USB descriptor/endpoint checks. An SD root-list command completed but did not
prove that storage was mounted and is not conformance evidence. TCP first exposed
a real `tcp_client` stack overflow; the client-task stack was increased from
4096 to 8192 bytes, the firmware was rebuilt and reflashed, and the same checks
then passed. USB was verified after moving the cable from COM to native USB.
The attached camera failed its boot probe with
`ESP_ERR_NOT_SUPPORTED` and is not conformant yet.

The mutation-enabled USB run on the same date exposed incorrect command-
argument wiring, which was corrected and reflashed. Its remaining `mkdir`
failure is not valid filesystem evidence because this board may have neither
an SD reader nor a card. The earlier directory-list `PASS` was also invalid:
the protocol's completion-only response does not prove a mounted volume. Both
results are treated as fixture-unavailable rather than requirement evidence.

A destructive direct-OTA run on 2026-07-26 used COM monitoring and Wi-Fi HTTP.
Version 2 was the known baseline in `ota_0`; raw version 3 was uploaded as the
first multipart part to `/update`. The target returned the specified success
text, restarted after two seconds, booted `ota_1` at `0x220000`, and reported
`App version: 3`. A second upload then installed raw version 4 into the now
inactive, previous partition `ota_0`; the target again returned the success
text, restarted, booted at `0x20000`, and reported `App version: 4`. Both TCP HIL
checks passed after each update. This verifies OTA alternation in both directions
(`ota_0` to `ota_1` and `ota_1` back to `ota_0`). The first run also exposed and
fixed a target edge case: camera deinitialization must succeed idempotently when
camera probing already failed during boot.

The same run enabled the ESP-IDF bootloader rollback state machine and verified
the failure path. A valid but deliberately fault-injected version 5 was uploaded
from healthy version 4 in `ota_0` to inactive `ota_1`. Version 5 booted once from
`0x220000`, restarted before calling `esp_ota_mark_app_valid_cancel_rollback()`,
and was rejected automatically. The next boot selected the previous healthy
version 4 from `ota_0` at `0x20000`. Normal firmware marks itself valid only after
the critical `app_main` startup sequence completes; failures that restart before
that point therefore retain the previous image. The fault injection is available
only when building with `Z1_OTA_ROLLBACK_TEST_FAILURE` set.

Multipart reception for both `/update` and `/updateffs` treats a temporary
five-second socket timeout as a recoverable transport gap. It permits at most
six retries after timeouts (about 30 seconds of retry allowance), resets the counter whenever data
arrives, and logs timeout counts plus progress every 256 KiB. This bound avoids
abandoning a valid upload during a brief Wi-Fi interruption without retaining
an HTTP worker forever. `test_ota_survives_receive_timeout` sends 4 KiB, pauses
for seven seconds, then completes a real OTA update; it is destructive and also
requires an explicit valid image through `Z1_HIL_OTA_IMAGE`.

Wi-Fi disconnect backoff is executed by a coalescing reconnect task. The ESP-IDF
event loop therefore no longer sleeps for the policy's retry delays and remains
available to process association, DHCP, and socket-related events.

The first physical delayed-chunk attempt on 2026-07-26 observed the intended
recovery: after the injected seven-second pause the target logged timeout 1/6
and accepted subsequent bytes. The hotspot link then stopped delivering data
for more than the complete retry window after 23 KiB, so the bounded receiver
terminated the request. This proved recovery from the original single-timeout
failure, but did not yet prove a completed delayed-chunk OTA.

A subsequent run on 2026-07-27 completed successfully in 122.30 seconds.
The target recovered after the injected timeout, received all 1,762,088
multipart bytes, validated the image, selected `ota_1`, returned the exact HTTP
success response, restarted, booted at `0x220000`, and marked the image valid.
The run also exposed an undersized Wi-Fi reconnect-task stack during intentional
restart; increasing that task from 3072 to 6144 bytes removed the overflow in
the final passing run. The HIL client now terminates response reception from
HTTP `Content-Length` instead of waiting for the rebooting server to close TCP.

Versions 2 through 5 above were temporary ESP-IDF application versions used to
make partition transitions unambiguous in the COM log. They are neither the
aggregate package-format version nor the product-facing `version` response. The
normal project application version was reset to 1 after the test.

Read-only HTTP HIL on 2026-07-26 verified the exact JSON response from
`GET /api/firmware/info`, the exact 404 response for missing SPIFFS resources,
invalid-JSON rejection by `POST /api/camera/resolution`, and non-multipart
rejection by both update endpoints. A valid camera-resolution request reached
the adapter and returned the expected controlled 500 response because the sensor
is unavailable. Initial WebSocket upgrade requests returned 404 because the
handlers were incorrectly registered after the wildcard route on port 80 and no
handlers were registered on the specified video port 82. The handlers were moved
to the dedicated server, version 1 was installed by OTA, and both `/ws_video` and
`/ws_preview` then returned HTTP 101 on port 82. The combined HTTP/TCP HIL suite
passed all nine checks that existed at that time. The HTTP suite now also
contains the Wi-Fi diagnostics schema check described below.

Wi-Fi diagnostics are available through read-only
`GET /api/wifi/diagnostics`. The response contains current connection state,
RSSI in dBm, radio channel, authentication mode, station IPv4 address,
boot-lifetime association/address/disconnection counters, the latest numeric
ESP-IDF disconnect reason, the current boot's numeric ESP-IDF reset reason, and
the bounded persistent Wi-Fi event log. The reset reason distinguishes a target
reboot from a host-only USB or network interruption after connectivity returns.
It does
not return saved credentials or BSSID. The HTTP HIL suite validates the schema
and sensible radio ranges whenever the endpoint is detected.

## Current fixture coverage

The executable suite covers native USB descriptors, framing recovery and
repeated round trips, TCP listener/capacity/concurrency/framing, cross-transport
operation, HTTP/WebSocket concurrency and interruption recovery, Wi-Fi scan and
diagnostics, runtime reads, an explicitly gated recoverable filesystem
operation, native USB reset, Wi-Fi persistence, destructive delayed-chunk OTA,
and SPIFFS replacement. SD tests require an explicitly declared reader/card because protocol
completion alone cannot prove a mount. Physical controller
version/status/diagnostic reads, BLE, camera detection, and camera streaming
now have dedicated fixture coverage. CAN, RF-control, motion, and recording
still need controlled fixture drivers; unavailable capabilities remain skips.

On 2026-08-19 a complete Makera Z1 fixture passed six new read-only cases:
physical controller version/status/diagnostics plus ten repeated queries,
physical `/sd/config.txt` listing/download with MD5 and identical USB/TCP
content, real JPEG streaming across disconnect/reconnect, and simultaneous
camera, HTTP, USB, and controller reads. The tests issue no motion, spindle,
laser, file-write, configuration-write, or update commands.

The same machine then ran the complete read-only selection against its installed
Makera factory firmware `0.1.13`: 41 passed, 7 failed, 7 skipped, and 60 were
deselected. WEB-020 now specifies the observed HTTP 400 response, so this is no
longer a confirmed specification difference. BLUFI error 8 is permitted by BLESEC-002;
the Wi-Fi diagnostics endpoint and project Web UI asset markers are local
extensions; and the UDP bind failure passed on isolated rerun. See
[`factory-firmware-spec-differences.md`](factory-firmware-spec-differences.md).
These results validate the fixture, not a repository-built firmware image.

The factory camera image was also used as an A/B diagnostic baseline on
2026-08-19. The extracted raw application from
`binaries/firmware-1.1.2.0.1.13.bin` delivered a valid physical OV3660 JPEG,
proving the sensor, cable, and fixture before the repository image was restored
by OTA. The repository release image then passed 2/2 physical camera cases,
including disconnect/successor streaming and simultaneous HTTP, native USB,
and controller reads. Three repeated BLE/native-USB/eight-client-HTTP/Wi-Fi
diagnostic load runs passed. The final configuration preserves BOOT-012 USB
startup ordering, permits ordinary allocations in PSRAM, reserves 16 KiB of
internal DMA heap until the first LIVE-010 camera initialization, and bounds
each camera DMA allocation to 8 KiB.

The final isolated physical regression completed with 35 read-only passes,
27 mutating passes, and two destructive passes, followed by all individually
isolated BLE cases. Eight read-only and 22 mutating cases were capability-gated
for unavailable COM, CAN, or mock-only fixtures. Five separately gated native
USB reset/disconnect/upload-resume cases passed 5/5, and the partial-image OTA
timeout case passed on isolated rerun. A missing physical `/sd/config.txt` was
restored from the byte-identical 5791-byte backup before its two read-only SD
cases passed; this restoration was test-fixture repair rather than generated
test data.

The factory baseline was extended on 2026-08-19 with physical SD removal and
reinsertion while native USB remained connected. Absent-card listing produced
only FILE-015 completion, file type became `nc`, and MD5/download failed while
USB, controller, HTTP, video, and TCP stayed available. Reinsertion remounted
without restart and restored the byte-identical 5791-byte `config.txt` with MD5
`f55bf8ae0242dd735b79580b7cdb3d5c`. An operator-selected existing AVI then
passed preview open/meta and three indexed JPEG frames. Five media/controller
cycles passed 25 physical executions, ten transport-stress cases passed in
110.04 seconds, and ten isolated native-USB resets all recovered. The detailed
factory-only evidence remains in
[`factory-firmware-spec-differences.md`](factory-firmware-spec-differences.md).

A later safe rerun against the still-installed factory image used physical USB,
Wi-Fi, BLE, SD, camera, and controller fixtures. The non-BLE read-only profile
passed 30 cases, skipped eight unavailable/optional fixtures, and exposed five
known factory/local differences: the local diagnostics endpoint, project WebUI
markers, normative M482/M483 labels, and the camera ownership recovery window.
Thirteen isolated BLE cases passed; protected-status and concurrent protected
status stopped at the already documented, specification-permitted BLUFI error
8. Six of seven unique-name SD mutations passed, and the seventh cleaned its
data and sidecar despite an omitted cancel reply. Same-credential USB Wi-Fi
provisioning passed. No OTA, SPIFFS, partition, motion, recording, CAN, or
configuration-file mutation was attempted. Physical controller verification
now ignores unrelated retained `0x90` console output and passed both tests on
rerun.

On 2026-08-09 an all-mock image was flashed from `build-hil-all`. COM reset and
boot diagnostics passed 2/2. The applicable native-USB mutating suite produced
44 PASS and three capability-gated SKIP; the old SD-009/CFG-001 XFAIL is
historical and is no longer part of current conformance results;
the remaining 30-case storage, controller, NVS, Wi-Fi, and USB group passed
without failure. Destructive HIL then installed the generated 1 MiB SPIFFS
image, verified runtime/serial/Wi-Fi persistence across a same-image OTA reboot,
and completed an OTA whose multipart body paused for seven seconds. All three
destructive cases passed. These results are mock-adapter and real ESP32-S3
transport/flash evidence; they do not claim a physical SD card, controller,
camera, or CAN bus.

The destructive update fixtures no longer assume that the scheduled reboot is
complete after a fixed three-second delay. They observe the selected TCP
service become unavailable and then return before a subsequent test may start.
This closes the old-boot race and verifies an actual reboot edge; delayed OTA
additionally requires a responsive newly enumerated native-USB endpoint.

The first 20-cycle USB/mock-SD endurance run failed after approximately eight
minutes with macOS/libusb `errno=5` on one bulk write. The device remained
enumerated and immediately answered `version` through a fresh handle. A clean
full rerun passed in 8:59, so the event is retained as intermittent host-handle
evidence rather than classified as a firmware deadlock. The HIL client now
reports the failed operation, backend codes, stale-handle candidacy, and exact
cycle/file/block context. It also uses a 100 ms post-frame quiescence window
while retaining the full initial response deadline; the unchanged 20-cycle
test passed in 3:09.

File-transfer phases now bypass that general quiescence window once their
protocol-defined terminal frame has been decoded. Unstructured command replies
retain the 100 ms window. On the same 2026-08-09 fixture, the unchanged
20-cycle endurance case fell from 191.45 to 156.73 seconds, and one unchanged
large-frame round fell from 83.05 to 66.00 seconds. The remaining time is
dominated by actual framed USB/file-worker traffic rather than fixed sleeps.

Extended USB stress then passed three rounds of upload/download for 63, 511,
2048, and 8192-byte blocks with files up to 64 KiB. Three separate 12 KiB,
three-block uploads reset the USB bus after block one; each re-enumerated link
continued from block two, completed block three, downloaded identical bytes,
and cleaned up. Repeated control requests and recovery after unframed noise also
passed. Reports remain local under `build/hil-*.json`.

On 2026-07-27 the expanded suite was run through native USB and station Wi-Fi
at `192.168.8.119`. The safe run produced 19 PASS, 12 capability/safety SKIP,
and three TCP stress failures. USB repetition/noise recovery, HTTP concurrency
and interrupted-request recovery, WLAN scan, runtime reads, simultaneous
USB/TCP access, Wi-Fi diagnostics, and all earlier HTTP/USB checks passed. A
separately gated native USB reset also passed re-enumeration and command
recovery. TCP capacity stress exposed resets before four stable clients could
be retained; subsequent fragmented and ordinary TCP requests became
intermittently reset while USB and HTTP remained responsive. This is retained
as failing evidence requiring target connection-slot/resource diagnosis, not
reported as a HIL pass. The machine-readable result is written to
`build/hil-current.json`.

On 2026-07-30 the TCP resource fix was retested on the same native USB and
station-Wi-Fi fixture. All six transport-stress checks passed: repeated USB,
USB noise recovery, byte-fragmented TCP input, four retained clients plus the
exact fifth-client rejection, four concurrent clients, and six consecutive
capacity-release waves. The result is recorded in
`build/hil-transport-current.json`.

On 2026-07-31 native USB disconnect handling was fault-injected with PyUSB bus
resets. A reset after half of an encoded command discarded the stale receive
fragment and the re-enumerated endpoint returned a valid response to the next
complete command. A separate mock-SD run reset the bus after the target had
requested block one of a 4096-byte upload; the same USB owner reactivated the
protocol, completed the pending block, downloaded identical content with MD5
verification, and removed the fixture file. These cases provide target evidence
for USB receive clearing and OWN-008 continuation without claiming direct
physical injection of TinyUSB transmit-queue saturation or no-progress timing.

The same 2026-07-31 mock-SD build also passed explicit upload cancellation with
both the partial target and its MD5 sidecar absent afterwards, a TCP root query
while USB retained an active upload, and a bounded full-volume run. The latter
filled only the volatile 512 KiB PSRAM-backed FAT volume with maximum-size file
blocks, observed the specified write-error retry, canceled the transfer, and
then completed a new upload/download after the released allocation was reused.
The destructive capacity case is hard-gated to `Z1_HIL_MOCK_SD=1` and therefore
cannot fill a physical card accidentally.

A combined mock-SD/controller image was then built and installed through the
seven-second delayed OTA test. The controller mock limits each read to seven
bytes so target decoding is exercised across frame boundaries. HIL uploaded a
1300-byte controller image plus configuration and factory fixtures, then drove
the C-, D-, and E-family start, geometry, indexed-data, and terminal exchanges.
All three published success diagnostics; configuration remained unchanged,
while the controller-image handoff and factory completion consumed their files
as specified. This verifies target composition and transfer logic but not the
electrical or timing properties of a physical UART/controller.

Persistence was validated on 2026-07-31 with a destructive same-image OTA
reboot. The fixture erased only `runtime/first_boot`, observed an immediate
`null`, recreated it with a controller-originated time command, and captured
the persisted counters and serial-number response. After OTA and automatic
station recovery at the same address, first boot and machine time were
unchanged, power-on time had not decreased, identity output was identical, and
Wi-Fi diagnostics showed a completed association and acquired address. This
run exposed and corrected an adapter bug where a missing string namespace was
reported as an NVS failure rather than the required missing value; target
readback now returns `sn = null`. Forced NVS driver errors still require an
instrumented persistence adapter and are not claimed by this physical run.

The generated 1 MiB `build/spiffs.bin` was installed through `/updateffs` on
2026-07-31 and survived the required reboot. The target then served the UI
index, CSS, and JavaScript with their exact MIME types, enumerated a fixture
MAINBOARD setting through `GET /api/config`, persisted its update through
`POST /api/config`, and rejected a newline-bearing value. This run found and
corrected both a dangling `Content-Type` pointer in chunked static responses
and the missing CFG-031 unlink before FAT rename. Eight repeated waves of HTTP,
USB, and TCP requests ran together, and both periodic UDP discovery and exact
four-client capacity transitions passed. The in-app browser runtime reported
no available browser backend, so visual/click automation remains pending even
though the installed browser resources and their live APIs passed HIL.

The web volume was refreshed on 2026-08-01 with an explicit current-settings
view. Existing MAINBOARD keys are sorted, marked as existing, and protected
from accidental rename while their values remain editable. New rows are marked
separately, unsaved changes are counted, unchanged records are not posted, and
reload retrieves the authoritative device state. The generated 1 MiB image was
installed through `/updateffs`; after reboot, updated HTML/CSS/JavaScript and
the live configuration read/update/persistence flow passed 2/2 HIL cases in
`build/hil-webui-existing-settings.json`. Browser discovery again returned no
available backend, so this run does not claim visual automation.

The complete mutating collection was also used as an endurance probe. It
exposed a host-fixture defect: session-scoped PyUSB handles remained invalid
after an intentional bus reset and caused unrelated later failures. USB and SD
clients are now function-scoped, explicitly release libusb handles, and all
three reset/re-enumeration cases pass consecutively. A subsequent eight-minute
mixed run passed 30 cases and skipped five unavailable physical fixtures, but
seven later HTTP/TCP cases timed out intermittently. The isolated HTTP, TCP,
UDP, mock-controller, and UI groups have passed; this long mixed-run result is
retained as an open RF/resource-endurance observation rather than being
misreported as conformance evidence.

The same session installed the SD-only mock build through OTA and passed all
eight mutating storage checks over native USB, including multi-block file
upload/download, MD5, rename/delete, path confinement, exact `gcodes` token
mapping, and diagnostic-log sentinel access. This is target-composition evidence
for the production FAT/VFS/USB paths, not physical SD-card conformance. During
descriptor inspection the required strings were found shifted because the
TinyUSB string table omitted index-zero LANGID. A new HIL assertion reproduced
the failure; after adding the LANGID entry and reinstalling through OTA, exact
manufacturer `Espressif`, product `MakeraZ1 (USB)`, and serial `123456` all
passed. Reports are stored in `build/hil-sd-mock-usb.json` and
`build/hil-usb-descriptors-current.json`.

Temporary Wi-Fi interruption recovery was physically exercised on 2026-07-30
against the mock-SD firmware at `192.168.8.119`. One test held an upload idle
for six seconds and completed after the then-implemented timer retry. The
current clarified test instead requires no retry during that bounded silence.
A second test transferred 128 KiB in 8192-byte blocks, deliberately closed TCP
halfway through, reconnected into the same lowest free logical slot, required
the target to repeat the outstanding sequence, completed the remaining blocks,
and verified the stored MD5. Both passed together; the machine-readable report
is `build/hil-file-transfer-recovery-final.json`.

UDP discovery was then observed directly on the station network. The target
emitted the five-field, no-line-ending payload on port 3333 with its station
IPv4 address and TCP port 2222. A capacity test retained four TCP clients,
observed `tcp-full=1`, closed all four, and observed the following periodic
advertisement return to `tcp-full=0`. Both read-only checks passed on
2026-07-31; AP-subnet delivery and the event/command-triggered three-packet
bursts remain portable-policy evidence rather than physical observations.

On 2026-08-01 the mixed transport baseline reproduced the open endurance
symptom: nine cases passed before HTTP concurrency timed out, after which the
station services were unreachable and stale native-USB handles reported I/O
errors. A host USB bus reset restored an immediate `ftype /` round trip without
restarting the application, while Wi-Fi remained disconnected. The target RF
scan still found `Away` at -51 dBm, but a complete manual connection attempt
ended with the exact terminal failure `ESP-IDF disconnect reason=4`
(`WIFI_REASON_ASSOC_EXPIRE`/inactivity). This separates current RF association
failure from the earlier TCP slot-capacity fix.

That historical run treated `wlan -s` as a save-only command. The current
specification no longer defines that option: NET-041 recognizes only `-d` and
`-e`, and successful `wlan <ssid> <password>` association persists credentials
under NET-012. The obsolete save-only HIL case has therefore been removed; the
remaining mutation test requires the normative IP and terminal responses plus
HTTP recovery. With Wi-Fi unavailable, ten independent native-USB and
mock-SD cases passed in 209.78 seconds, including repeated requests, malformed
input recovery, file mutations, MD5/cache behavior, logging, cancellation, and
mock-volume exhaustion/recovery. The report is
`build/hil-usb-mock-sd-offline.json`.

The remaining USB transmit fault cases were then moved out of the FreeRTOS task
into `UsbTransmitDrain`, which is the same state machine now composed with the
live TinyUSB endpoint. Its instrumented host port verifies short accepted
writes, flushing every accepted fragment, pop only after whole-frame completion,
strict expiry after more than 500 ms without progress, recovery by draining the
next queued frame, and retaining/restarting the front frame across disconnect.
The queue test also runs four concurrent producers and proves that exactly 30
frames are admitted. This closes the production-composition gap without
claiming that a physical host can force TinyUSB's internal FIFO to stall. Host,
24 tool tests, and the ESP-IDF `sd,controller` mock build passed; the resulting
image is 0x1a6d60 bytes with 17 percent free in each 2 MiB OTA partition.

Controller HIL was made independent of station networking on 2026-08-01 by
routing its status, diagnostic, version, and test-transfer commands through the
native USB protocol fixture. The existing snapshot and all-three-transfer cases
both passed over USB while Wi-Fi remained unavailable. A new test-only command
can inject a one-byte, invalid geometry packet, allowing the target to verify
cancel, preservation of the staged firmware, and a subsequent successful retry.
The updated `sd,controller` image builds successfully at 0x1a6e20 bytes. It was
flashed over COM and boot-checked before moving back to application USB. The
malformed-geometry case passed in isolation, and the subsequent complete
controller group passed all three mock cases: retained snapshots, all three
normal transfer families, and cancellation followed by successful retry. The
external physical-controller declaration remained correctly skipped. Reports
are `build/hil-controller-malformed-geometry.json` and
`build/hil-controller-usb-complete.json`.

The TCP/UDP transport refresh on 2026-08-01 exposed a fixture-ordering issue:
the discovery capacity case opened four host sockets without first proving that
each had been admitted, and it could begin while client tasks from the preceding
stress case still owned slots. The fixture now waits beyond the normative
receive window and requires a normal framed response from every retained client
before checking discovery. After a same-image OTA reset, the isolated transition
and the complete sequential ten-case transport suite passed. Coverage includes
USB repetition and noise recovery, fragmented TCP input, exact fifth-client
rejection, four-client concurrency, six slot-reuse waves, service recovery, and
the discovery transition `tcp-full=0→1→0`. The complete report is
`build/hil-transport-full-after-fixture-fix.json`.

The same transport coverage was refreshed after the controller fault-injection
image was installed on 2026-08-01. One initial USB/TCP coexistence attempt saw
a TCP connection timeout while HTTP remained reachable, but TCP recovered
without a target reset. Ten immediate repetitions of the coexistence case then
passed. A sequential transport run also passed all ten USB, TCP, and UDP cases
in 77.92 seconds, including four concurrent clients, fifth-client overflow,
six capacity-reuse waves, fragmented input, and discovery `tcp-full=0→1→0`.
The first parallel host invocation was discarded because two pytest processes
contended for the single native USB interface. The retained report is
`build/hil-tcp-stress-sequential.json`; the isolated timeout remains motivation
for a longer endurance run rather than evidence of a persistent service loss.

Cross-transport mock-SD HIL on 2026-08-01 then added persistent configuration,
filesystem mutation, and file-owner contention coverage. The run exposed and
corrected a target wiring bug where both USB and TCP passed the complete
`config-get`/`config-set` command to services expecting only the recognized
argument slice. After OTA installation, USB and TCP mutations observed the same
configuration bytes; TCP mkdir/move/remove effects were independently verified
through USB; and an active USB upload rejected TCP before cancel released the
owner for a successful persistent-socket TCP upload. Three cases passed. The
fourth was an explicit XFAIL under the former SD-009 short-name policy,
while CFG-001 requires `/sd/config.default`, whose seven-character extension
could not be created by that former FAT policy. The current SD-009 allows the
name, so the test is now a positive conformance case. No implementation policy
was changed to hide the conflict in that historical run. The report is
`build/hil-mock-cross-transport-final.json`.

The inverse ownership case passed separately: a persistent TCP upload retained
the global file owner while USB received the exact limit response, then TCP
cancel released ownership and USB immediately completed an upload/download.
Together the two directions verify symmetric arbitration rather than only one
preferred transport. The report is `build/hil-mock-ownership-reverse.json`.

Mock-SD file-transfer error HIL was extended on 2026-08-01 with three cases.
A persistent TCP upload accepted block one, consumed 51 duplicate block-one
packets, repeated its outstanding block-two request, and produced exact bytes
when independently downloaded over USB. A download canceled by the USB host
returned the exact terminal message, preserved its source, released ownership,
and allowed an immediate successor upload/download. Finally, both absent and
malformed MD5 sidecars advertised the required fallback digest while retaining
the original data; a normal re-upload recreated a valid sidecar and restored
end-to-end digest verification. All three passed in 93.56 seconds. The counter
injection deliberately uses one persistent TCP task rather than conflating
sequence behavior with USB worker-queue pressure. The report is
`build/hil-mock-transfer-errors-final.json`.

NVS boundary fault control is available only in a build selected with
`--mock nvs` or `--mock-all`. `mock-nvs fail-open` rejects namespace access,
`mock-nvs fail-commit` rejects mutations before flash commit, and
`mock-nvs clear` restores normal operation. The persistent NVS backend is not
replaced. HIL additionally selects the controller mock to create a known
`runtime/first_boot` value, verifies exact protocol failures, clears the fault,
and requires the original value to remain readable. Run the gated case with
`Z1_HIL_MOCK_NVS=1`, `Z1_HIL_MOCK_CONTROLLER=1`, and
`Z1_ALLOW_MUTATION=1`.

This fixture passed on native USB on 2026-08-09 after exposing an ESP-IDF NVS
transaction detail: closing a handle does not discard an uncommitted mutation
from the shared in-memory cache. The adapter therefore consumes an injected
commit fault before calling `nvs_set_*` or `nvs_erase_key`, while retaining the
post-mutation guard for races. The test confirmed that both injected open and
commit failures are reported, the prior `runtime/first_boot` value remains
unchanged, and normal access resumes after clearing the fault. The report is
`build/hil-nvs-fault-usb-fixed.json`; the flashed image also passed the two-case
reset diagnostics in `build/hil-nvs-fixed-boot.json`.

The all-mock regression collected 94 cases on 2026-08-01. Its first pass
recorded 62 PASS, 27 capability-gated SKIP, one expected configuration-name
conflict, and four failures. Two storage failures shared the HIL retry defect
described above. A manual WLAN reconnect then exposed a real polling race:
ESP-IDF could reach `address_ready` before the 100 ms policy poll observed the
transient `associated` state, producing a false ten-second timeout and a
dependent TCP failure. The portable policy now treats an assigned address as
proof of prior association. Host regression, target build and OTA installation
passed; the formerly failing WLAN association and simultaneous USB/TCP cases
both passed in `build/hil-wifi-fast-reconnect.json`. The initial aggregate
report remains `build/hil-all-mock-full.json` as failure evidence; corrected
storage evidence is retained separately rather than rewriting that result.

Additional target tests close two portable-to-target gaps. Four simultaneous
TCP clients now issue recording, serial-number, runtime, and status commands;
all receive the exact response type and payload for their own origin before a
fifth cleanup command verifies slot reuse. A second case sends a TCP-originated
command across the controller TX bridge, consumes the mock's deliberately
fragmented controller-origin frame, runs the mainboard serial service, and
observes the framed UART reply in controller diagnostics. The report is
`build/hil-tcp-local-routing.json`. Download timing is also exercised through
the real ESP timer: ten seconds of inactivity produces the exact terminal
timeout, preserves the source, releases global ownership, and permits a new
upload/download. Separate malformed-protocol injection sends 51 empty data
frames to exercise the exact abort boundary. A separate sequence-zero request
against the mock's ignored seek returns the current content before an explicit
cancel, so both the normative offset behavior and the subsequent source
download pass. Reports are `build/hil-download-timeout.json`
and `build/hil-download-errors.json`.

An alternate local Web UI trace was analysed on 2026-08-08 without adding its
copyrighted files or paths to the repository. The UI attempted an undocumented
WebSocket connection on port 81, while the implemented and specified video
WebSocket on port 82 upgraded successfully. No port-81 endpoint was added
because its protocol is unknown and WEB-001/WEB-003 only define ports 80 and
82. The observed MIME types and 256-byte static-file chunks were also retained:
changing either would contradict WEB-011/WEB-012. An opt-in large-asset HIL
check now accepts a private path through `Z1_HIL_STATIC_ASSET` and a bounded
timeout through `Z1_HIL_STATIC_ASSET_TIMEOUT`. The committed implementation
served the complete local asset in 10.71 seconds; the report is
`build/hil-static-baseline.json`. A trial that combined multiple HTTP chunks
into larger transport writes transferred only 11,214 of 106,343 bytes in 15
seconds, so that unproven implementation was removed before commit.

Portable coverage was regenerated on 2026-08-19 after the specification-alignment,
streamed-play resource/diagnostic, controller-transfer allocation, and listing
allocation work. All 853 host tests passed with 96.20 percent line (9286/9653),
98.52 percent function (931/945), and 86.69 percent branch (3835/4424)
coverage; all 55 Python tooling tests also passed. The larger denominator now
includes the subsequently added production policies and public inline methods,
so the percentages are not directly comparable to the earlier 8151-line
snapshot. USB production policy remains at 100 percent line coverage for
protocol state, receive staging, transmit drain, and timeout tracking; the
remaining USB limitation is physical TinyUSB endpoint control. The generated
report remains local under
`build/host-coverage/coverage/`; release automation publishes the equivalent
report and badge.

The largest uncovered portable source is the play controller at 35 lines;
several are the newly added invariant and invalid-cache corruption diagnostics,
which valid public operations deliberately cannot trigger. Smaller reasonable
future targets are BLUFI wire/fragment errors, runtime-counter failures,
diagnostic-log recovery, and discovery boundaries. AVI and CAN PDO/TPDO retain
defensive bounds and dictionary-corruption guards that cannot be produced
through their validated public APIs. These coverage limits are separate from the
remaining conformance limits: physical SD media, controller UART, CAN bus,
camera behavior, RF-loss endurance, and forced TinyUSB endpoint stalls still
require their corresponding hardware fixtures or lower-level instrumentation.

On 2026-08-19 the refreshed ESP32-S3 mock profile used live native USB, BLE,
and station Wi-Fi with mock SD, camera, controller, and NVS. Read-only HIL
passed 33 cases with ten explicitly unavailable physical-fixture/static-asset
skips. The complete mutating group passed 44 cases in one 328.03-second
process, with five explicitly unavailable serial/network-fault fixture skips.
This includes runtime/storage/transfer endurance, three USB-reset upload
continuations, NVS, controller, filesystem, routing, SoftAP, and web
configuration. Four destructive
non-BLE cases passed, covering interrupted multipart recovery, SPIFFS install,
partial OTA finalization/rollback, and persistent same-image OTA. All 15
read-only BLE cases and encrypted provisioning passed in isolated processes;
the reset case additionally passed through same-image OTA, BLE disconnect,
native-USB disappearance/re-enumeration, and renewed advertising.

`tools/run_hil_isolated.py` gives aggregate read-only, mutating, and destructive
groups exact pytest directory selections, then runs every BLE node in its own
process. A regression test verifies that a BLE node cannot accidentally be
combined with the broad `tests/hardware` selection. USB-reset fixtures release
and rediscover macOS/libusb handles between post-reset packets, and failed OTA
re-enumeration probes dispose every candidate handle before retrying.

That run exposed two target resource defects rather than test timeouts. A 1 ms
controller-consumer delay rounded to zero at the configured 100 Hz FreeRTOS
tick and starved startup before Wi-Fi/USB; the consumers now use the normative
10 ms cycle and PSRAM stacks. Repeated maximum-size USB frames also triggered a
panic reset with the shared 8192-byte worker budget. Receive/decode now uses a
dedicated 16384-byte stack, file/FAT processing uses 12288 bytes, and local
commands retain 8192 bytes. The formerly panicking 12-case endurance sequence
then passed in 207.73 seconds.

The HIL transfer driver was aligned with the revised specification during the
same run: upload start is silent and MD5-first, completion waits for the `0x90`
ownership-release event, HFTU-024 recovery never duplicates a start, and
download output omission uses HFTD-005/HFTD-008 B1/B2/B6 repetition. TCP slot
reuse now accepts a retained prior response under TRN-004. Sequence zero uses
the HFTD-006 modulo offset and, when the mock seek fails, continues from the
existing position rather than requiring the obsolete immediate-abort behavior.

The GPIO0 heartbeat is split at the same production boundary: portable tests
verify the initial high level, exact 1000 ms delay, repeated inversion, and no
side effects after configuration failure. The ESP-IDF adapter retains the
specified push-pull output configuration with both internal pulls and GPIO
interrupts disabled. A target build verifies composition; electrical level and
one-second wall-clock accuracy still require a probe or oscilloscope.

The first physical boot of that refactor exposed a heartbeat-task stack
overflow with the inherited 2048-byte allocation. The task now has a documented
4096-byte stack budget. After rebuilding and reflashing over COM, both serial
discovery and the mutating reset/healthy-boot diagnostic passed without panic,
watchdog, assertion, or stack-overflow output. The report is retained as
`build/hil-heartbeat-boot-fixed.json`; it proves healthy composition but not the
electrical waveform.

## Physical USB cable reconnect recovery (2026-08-20)

Both factory firmware 1.1.2.0.1.13 and the repository firmware could leave the
Z1 native USB port absent after unplugging and reconnecting its cable. Wi-Fi and
controller communication remained alive, and restarting the whole ESP restored
USB, identifying recovery of the USB peripheral rather than a machine reboot as
the safe target. A machine reboot is specifically unsuitable because G-code is
streamed to the controller and a paused job must remain an active machine state.

The target now arms a portable reconnect scheduler from TinyUSB suspend/unmount
callbacks. A normal FreeRTOS worker waits one second, then drives the ESP32-S3
DWC `USB_SRP_BVALID_IN_IDX` low for 100 ms and high again. It retries at a
bounded interval until mount/resume cancels the schedule. Callback code neither
delays nor changes registers, and the recovery never restarts the ESP,
controller link, playback session, or paused/running job. Portable tests verify
the delay, low/high ordering, cancellation, retry, and re-arming behavior.

The release image `build-usb-bvalid-recovery/mainboard_firmware.bin` was
1,480,624 bytes and fitted the normative 0x190000-byte OTA partitions with
0x26850 bytes free. It was installed through `/update`; the expected USB bus
absence and fresh application enumeration both occurred after the scheduled
OTA reboot. Two subsequent manual five-second cable unplug/replug cycles each
re-enumerated as VID:PID `303a:4002`. After both cycles, the two native USB
read-only HIL cases passed, `sn-get`/`diagnose` replied, HTTP and TCP remained
reachable at `192.168.8.196`, and controller status remained idle. Wi-Fi
diagnostics retained `station_starts=1`, `associations=1`, and
`disconnections=0`, proving that neither physical cycle restarted the ESP or
network service.

## Pending-fixture reduction campaign (2026-08-20)

The physical-evidence matrix was audited row by row and its 94 genuine pending
fixtures were classified by actionability. After the Z1 returned online, a
focused read-only campaign passed 12/12 SoftAP/Wi-Fi query, runtime, USB, TCP
fragmentation, four-client capacity, fifth-client rejection, slot-reuse, and
recovery cases. The report is
`build/hil-pending-readonly-audit.json`.

A recoverable-mutation campaign then passed 13 cases and skipped only the
mock-only full-volume injection. It physically covered SD upload/download,
MD5, rename/delete, G-code cache mapping, cancellation cleanup, network-pause
continuation, download timeout/error recovery, SoftAP mutation/restoration, and
the configuration API. The report is
`build/hil-pending-mutating-audit.json`.

That campaign exposed a fixture-safety defect: the configuration API test
removed `/sd/config.txt` instead of restoring the pre-test file. The original
5791-byte backup was immediately restored and verified with SHA-256
`1dd558bd52ab15f025c0ac96bddda0d76766afbec2b0efccc2ddabdf1379e27a`.
The test now captures the original bytes, restores them in cleanup, and verifies
the restored download. Its isolated rerun passed and retained the same digest;
the report is `build/hil-config-restore.json`.

## DIAG-025 release-log verification (2026-08-20)

The first physical custom-data check proved BLUFI frame acceptance but found no
mandatory informational records in the enabled SD diagnostic mirror. Release
logging globally defaults to WARN for size, so the target adapter was changed
to retain and enable only the normative `APP_BLUFI` and `Custom Data` INFO tags.

Clean standard and compact release builds both produced a `0x169830`-byte
application with `0x267d0` bytes free in the specification's `0x190000` OTA
slots. The standard image was installed through `/update`; HTTP completion,
USB bus absence, and fresh USB enumeration all passed. The physical DIAG-025
case then passed with the exact length and lowercase hexadecimal records in
`/sd/serial.log`. Its report is `build/hil-diag025-fixed.json`.

## Physical live-video preemption (2026-08-20)

Two real-camera WebSocket clients exposed that the second owner could stream
while the first never received its mandatory MEDIA-003 record. Live JPEG and
arbiter control sends could overlap on the old socket. The target now serializes
those sends with a bounded mutex. After OTA installing the `0x169890`-byte
release image, the physical test passed with real JPEGs and the exact compact
old-owner JSON. The report is `build/hil-pending-media-preemption.json`.

Subsequent repetitions exposed a second transport race: an external live task
called ESP-IDF's low-level `httpd_ws_send_frame_async()` directly while the HTTP
server task could receive or close the same socket. The API name is historical;
the call performs the write in its caller. Live and preemption output now uses
the blocking `httpd_ws_send_data()` queue, and ownership changes wait for an
explicit old-task completion token before starting the next generation.

The resulting standard release image was `0x169a10` bytes, leaving `0x265f0`
bytes free in each normative OTA slot. OTA installation and USB
re-enumeration passed. Ten consecutive executions of the complete physical
camera suite then passed (30/30 cases), including repeated disconnect/reconnect,
exact two-client preemption, and camera operation during HTTP, USB, and
controller reads. Reports are retained as
`build/hil-camera-queued-send-1.json` through
`build/hil-camera-queued-send-10.json`.

The recoverable physical recording guard was then strengthened beyond command
acknowledgements. With the controller continuously reporting `Idle`, M951 was
accepted, the request became visible in status, repeated task intervals elapsed,
and `/sd/videos` remained byte-for-byte unchanged; M952 completed cleanup. The
report is `build/hil-recording-idle-guard.json`. This is negative-condition
evidence only: producing a real segment still requires a deliberately controlled
running or streamed-play fixture.

Saved SoftAP startup was verified with a two-reboot restoration transaction.
The test retained the original channel, password, and enable state; stored
distinct temporary values; OTA-reinstalled the current image; and observed the
temporary tuple after startup. It then restored the original tuple, performed a
second OTA reboot, and verified exact equality. The first run exposed a fixture
race where an asynchronous reboot broadcast was mistaken for an `ap get` reply;
the helper now selects only the normative response and polls boundedly for
service readiness. The corrected report is
`build/hil-softap-startup-restore.json`. Independent AP visibility and client
authentication remain separate RF evidence.

The repository image's installed motion controller was then rechecked rather
than treated as an absent fixture. Physical version, idle status, diagnostics,
and ten repeated status exchanges passed over the native-USB-to-UART path. The
report is `build/hil-physical-controller-refresh.json`. This closes the basic
bidirectional integration boundary; electrical timing, forced UART faults, and
controller-initiated destructive transfer families remain separately gated.

The normal controller configuration refresh was subsequently observed without
issuing a controller mutation. A release build retained the normative
`cfg_LPC1768` INFO lifecycle tag, `/sd/serial.log` captured the controller's
`0xd1` start request, the fixed 512-byte `0xd2` layout response, and requested
`0xd3` data. `/sd/config.txt` had SHA-256
`9279f939b336085101fcc96d66a6e847a256d34d6f1cc3ba49afdb68b9367af3` both
before and after the OTA reboot. The physical controller suite then passed 2/2,
including ten repeated status exchanges. This proves that startup supplies the
SD configuration to the controller; it does not by itself prove that the
controller contains no persistent storage. The retained trace is
`build/controller-config-startup.log`.

## Physical stale OTA recovery (2026-08-21)

A failed controller firmware attempt left the machine consistently reporting
`OTA:3,0`. The target adapter cleared the persisted phase when a replacement
aggregate opened, but did not clear the host-visible phase and progress atomics,
so Studio could continue observing the stale failure for the rest of that boot.
The adapter now clears both volatile fields together with the persisted phase,
matching UPD-042 at the target boundary.

The host suite passed and the standard release image was 1,481,376 bytes,
leaving `0x26560` bytes free in each normative OTA slot. The image was installed
through `/update`; USB disappeared, re-enumerated, and answered after the A/B-OTA
reboot. A checksum-valid empty aggregate was then uploaded and consumed to
exercise aggregate-open recovery without writing controller firmware. Status
reported `OTA:0,0` immediately, three consecutive checks after a second
confirmed ESP32 reboot also reported `OTA:0,0`, and the stale
`/sd/.md5/firmware.bin` sidecar was removed. Controller communication remained
active as `C:1` with version `1.1.2.0.1.13`. The separately observed controller
RX alarm repeats on an approximately ten-second interval and is not treated as
evidence of an OTA-state failure.

## Community controller startup integration refresh (2026-12-13)

The physical Z1 was rechecked with community controller firmware `2.3.1c` and
the repository ESP image reporting `0.1.13c`. Read-only version, status, and
diagnostic exchanges confirmed the combined identity
`2.3.1c.0.1.13c`, an idle controller after its brief startup `Home` state, and
the connected-controller field `C:1`.

An empty temporary `/sd/serial.log` then captured the controller-initiated
configuration refresh across a power cycle. The trace contained the `0xd1`
start request, `0xd2` layout response with 512-byte frame size, controller data
request, and `0xd3` data response. The 5,778-byte `/sd/config.txt` remained
byte-identical at SHA-256
`e0cbda0a3caecf93453fa966cb12cf4850fdc6e544bb77b298be469abc628af2`.
Because `serial.log` did not exist before the test, cleanup removed the
temporary file and verified its original absence. The Shelly output was also
verified off at completion.

This is target-runtime and physical controller-link evidence only. No motion,
USB, OTA, aggregate update, or controller firmware write was requested, and it
does not validate the destructive firmware-transfer path.

## Physical combined ESP and controller update (2026-12-13)

With explicit authorization for the destructive write, the physical Z1
received a 1,819,012-byte aggregate containing ESP `0.1.13c` and the pinned Z1
controller image `2.3.1c`. The package had SHA-256
`a54058d24382b98ec3d820636834c4455d745e8e5e57445a98da02fb05fcf125`
and MD5 `ace0798502501bc70911e58bbea6e14b`; the target-side MD5 matched before
the case-sensitive `upgrade` trigger was sent. Upload over TCP took 73.222
seconds.

The ESP restarted into the updated image and the controller handoff completed
before TCP became available. The first reachable status therefore already
reported `OTA:0,0`; the three-second `OTA:4,100` display was not directly
observed. Completion is instead supported by the runtime state and source
contract together: `/sd/lpc1768.bin` was absent, and that staged file is removed
only by the controller-transfer completion path. `/sd/firmware.bin` was also
absent, the controller reported `2.3.1c`, `C:1`, and `Idle`, and a separate cold
boot reproduced the healthy identity and link state.

The 5,778-byte `/sd/config.txt` remained byte-identical at SHA-256
`e0cbda0a3caecf93453fa966cb12cf4850fdc6e544bb77b298be469abc628af2`.
The temporary diagnostic mirror was restored to its original absence, all
update files remained absent after cold boot, and the Shelly output was
verified off. No motion command or USB operation was used. Exact physical
progress-display capture and failure, cancellation, timeout, and malformed
controller-transfer paths remain outside this evidence.

## Physical LPC read-only regression (2026-12-13)

The physical-controller HIL was expanded from two basic cases into three
transport-aware read-only cases. It now validates the exact combined controller
and ESP identity, five-axis aggregate status structure, controller diagnostics,
twelve alternating read cycles spanning the ten-second UART inactivity window,
and four persistent TCP clients reading controller snapshots concurrently. The
same optional HIL JSON report now retains frame types, payloads in hexadecimal
and ASCII, and elapsed time for every observed read.

The first development execution exposed a fixture timing assumption rather than
a firmware failure: TCP port 2222 was available while the retained controller
version was still empty and status was passing through the startup `Home` state.
The preflight now waits for the populated controller version and then requires
three consecutive `Idle` samples. Assertions during the actual regression were
not weakened; every later status must remain `Idle`, every diagnostic must show
`C:1` and RSSI insertion, and the controller version must equal the configured
expected value.

The final TCP execution passed 3/3 cases in 26.32 seconds with controller
`2.3.1c` and ESP `0.1.13c`. The reviewed report contained 54 observations: five startup
`Home` and 27 `Idle` responses, 11 diagnostics, raw and combined version
responses, no routed `ALARM:` frame, and a maximum completed-read time of
411.103 ms. It was generated below `build/` and removed with the reproducible
build output after review. Only the preflight accepted `Home`; every status in
the regression remained `Idle`. Z1 power was verified off afterward.

This is end-to-end target-runtime evidence for TCP through ESP routing, retained
controller snapshots, and the physical UART/controller link. It is not a raw
UART waveform or direct LPC electrical-timing capture. The suite sent only
`version`, `?`, and `diagnose`; it issued no motion, reset, file, update, USB, or
controller-write operation.

## Extended controller queries and homing (2026-12-13)

The controller source at tag `2.3.1c` was reviewed before expanding the physical
suite. The read-only catalog added `M114.2`, `M119`, `G28.6`, `M115`, `$G`, and
`$#`; each command is followed by a fresh aggregate status that must remain
`Idle`. The complete TCP read-only execution passed 4/4 cases in 26.09 seconds
with 60 evidence records and 34 `Idle` status observations. No motion command
was present in that run. This was an exploratory safety run, not LPC firmware
conformance evidence. The continuing ESP regression retains only `M114.2` as a
representative transparent-routing stimulus.

The separately gated motion execution used direct `G28.2`, not `$H`, after three
consecutive `Idle` samples. It passed in 7.65 seconds with 18 evidence records:
ten observed `Home` states, seven `Idle` states including the stable preflight
and completion, and an `ok` command response. No `Alarm` state was observed.
This establishes physical machine-behavior evidence for homing and end-to-end
status visibility through controller UART, ESP routing, and TCP. It does not
validate LPC homing logic, motion accuracy, electrical timing, or deliberate
endstop-fault behavior. The Shelly output was verified off at 0 W after the run.

## Installed-image runtime and raw configuration gaps (2026-12-13)

Additional TCP reads separated repository/target-build evidence from the image
already installed on the Z1. The installed ESP identified as `0.1.13c`, but two
fresh exact `time` requests produced no response and `sys-time` returned the
older `YYYY-MM-DD HH:MM UTC` timestamp shape rather than [RUN-042]. The strict
runtime test therefore remains failed for that installed image; its assertions
were not relaxed.

The existing `/sd/config.txt` downloaded successfully, its advertised MD5
matched the downloaded bytes, and completion ownership was released before the
next command. A raw `config-get sd SD_OK` then returned type `0x90` payload
`sd: SD_OK is not in config\r\n` even though the same freshly downloaded file
contains that parsed key. Source inspection found that the installed adapter's
namespace assumption did not implement [CFG-010] and [CFG-012]. The repository
implementation now forwards raw keys, performs the normative 511-byte fresh
read and hash lookup, and preserves raw keys for updates. Portable tests and a
fresh ESP32-S3 target build pass, but physical closure requires installing that
new image and rerunning the strict read-only cases. No flash occurred during
this investigation, and the Shelly output was verified off after every run.

[CFG-010]: https://github.com/f355/esp32_cnc_spec/blob/main/06-storage-and-configuration.md#cfg-010
[CFG-012]: https://github.com/f355/esp32_cnc_spec/blob/main/06-storage-and-configuration.md#cfg-012
[RUN-042]: https://github.com/f355/esp32_cnc_spec/blob/main/10-runtime-and-can.md#run-042

## Installed-image runtime and configuration closure (2026-12-13)

The corrected release image was installed through one HTTP OTA attempt without
USB. It retained the community identity `0.1.13c`. Strict TCP HIL then reported
passes for exact `time` and slash-form `sys-time` payloads, serial readback, raw
`config-get sd SD_OK`, downloaded-file MD5 verification, and byte identity of
the existing `/sd/config.txt`. A later post-run audit found that the response
fixture selected type `0x83`, while [RUN-002] requires `0x90` for the runtime
commands. The payload and transport observations remain valid, but those
runtime PASS results do not establish packet-type conformance.

The physical controller regression passed 4/4 read-only cases on the corrected
image. A broader `readonly and not usb` run reached 32 passes and 11 declared
fixture skips before a physical `wlan` scan was followed by temporary host DNS
resolution failures. Eight later cases consequently failed to resolve
`cnc.away`; direct IP, HTTP, and TCP access recovered without reboot. Repeating
the scan and all affected SD, SoftAP, and TCP-stress cases by the selected IPv4
address passed 9/9, with only two native-USB cases skipped. The HIL fixture now
resolves a configured hostname once at session startup so later target checks
do not depend on resolver availability.

The exact installed build is retained under `build/installed-b40febd/`, the
fresh reproducible release profile under `build/release-community/`, and HIL
reports under `build/hil/`. No manually created target build or report remains
in `/private/tmp`.

## Complete TCP read-only physical baseline (2026-12-13)

The physical-Z1 profile was made explicit in the private HIL configuration:
TCP through `cnc.away`, physical SD, OV3660 camera, BLE, and controller
`2.3.1c`, with native USB excluded. The complete selection
`hardware and readonly and not usb` collected 51 cases and completed in
343.44 seconds with 44 passes, seven declared-fixture skips, and no failures.
The machine received no motion, reset, file mutation, update, or destructive
command. The machine-readable report is retained at
`build/hil/z1-readonly-tcp-20261213.json`.

The reported passes cover BLE/BLUFI identity, GATT, error recovery, exact wire
replies, and protected status; HTTP identity, diagnostics, error paths, both
WebSocket upgrades, and concurrent requests; physical camera detection, JPEG
streaming, disconnect recovery, and client preemption; controller identity, status,
diagnostics, ordinary LPC forwarding, alternating reads, and four concurrent
TCP readers; SD listing, configuration download, and MD5; runtime and Wi-Fi
reads; SoftAP queries; TCP framing, capacity, concurrency, and slot reuse; UDP
discovery; and installed web assets.

A post-run audit invalidated the runtime-and-serial node as conformance
evidence: it filtered for the implementation's type `0x83` even though
[RUN-002] requires `0x90`. The other 43 pass results are unaffected. The HIL
assertion now finds each exact runtime payload independently of unrelated LPC
broadcasts and then requires type `0x90`. The services were corrected to emit
`0x90`; 862 portable tests, 97 Python tests plus 11 subtests, and a fresh
ESP32-S3 release build pass. Physical closure requires installing that image
and rerunning the corrected read-only node.

The seven skips were intentional and explicit: three mock-camera cases, one
mock-controller case, one CAN fixture case, one preview case without a selected
physical AVI, and one large-static-asset case without a selected asset. They
are not counted as physical evidence. The run supports moving wall-clock target
composition, TCP connection-capacity, physical controller forwarding, and TCP
origin-aware dispatch from `Pending fixture` to `Partial`; their narrower
set/persistence, fault-injection, electrical, packet-level, and streamed-play
boundaries remain open. Shelly output was verified off at 0 W after the run.

## Corrected runtime packet-type physical closure (2026-12-13)

Post-run inspection of retained JSON reports found that the earlier runtime
rerun was false-green: its fixture selected implementation type `0x83` while
[RUN-002] requires `0x90`. Commit `89b9581` changes serial-number, wall-clock,
and runtime-command responses to `0x90` and makes the HIL assertion reject a
matching payload on any other type. Regression coverage explicitly retains an
unrelated LPC `ok\n` frame while rejecting the former `0x83` response.

The release image with SHA-256
`12f53a534c869e6e813731905410190c9ac9af5d32b97ecd225685216ae50375`
was installed through one HTTP OTA attempt. The target reboot and TCP return
were observed. Fail-first inspection of
`build/hil/z1-runtime-packet-type-89b9581.json` found zero `FAIL` entries and
one `PASS`. The complete read-only TCP rerun retained at
`build/hil/z1-readonly-tcp-89b9581.json` likewise found zero `FAIL` entries,
44 `PASS`, and seven declared-fixture `SKIP` entries. The Z1 was then powered
off, and the Shelly reported output disabled at 0 W.

[RUN-002]: https://github.com/f355/esp32_cnc_spec/blob/main/10-runtime-and-can.md#run-002

## Physical streamed-play normal path and throughput (2026-12-13)

Source inspection found that the production TCP dispatcher left the `0xb7`
play-status sink empty even though routing and the portable dispatcher supported
it. The target wiring now returns the shared play session's requester-local
status. A release ESP32-S3 build passed before its raw mainboard image was
installed through HTTP OTA on the physical Z1.

The first physical case deliberately used only LF-terminated comments but was
too long for its original 45-second deadline. That expectedly retained an
active play file during the failed assertion and exposed a fixture-cleanup gap.
The run was recovered with the controller's normal `abort 1` path; the play
status returned to `|`, both temporary files were removed, and MPos/WPos were
unchanged. The failed report remains at
`build/hil/z1-streamed-play-precommit.json` as investigation evidence.

The corrected fixture always aborts any still-active playback before restoring
its temporary SD file. Fail-first inspection of the corrected and throughput
reports found zero `FAIL` entries. The normal 128-line run observed `0xb7`
transition from `|` to the exact path plus sidecar MD5 and back to `|`, while
the physical controller produced its source-defined two-beep completion signal.
Both five-axis coordinate vectors were byte-for-value unchanged.

Start-to-stop timing includes the controller's source-defined 300 ms initial
delay and the complete ESP SD, UART, and LPC parsing path. With play status
sampled four times per second, the measured comment-only results were 128 lines
in 1.242 seconds (103.1 lines/s), 512 in 6.873 seconds (74.5 lines/s), and 1,024
in 24.891 seconds (41.1 lines/s). These are end-to-end observations, not pure
LPC parser benchmarks; the decline with file length requires separate analysis
before any maximum sustained-throughput claim. Z1 mains power remained on
throughout the measurement series, exceeded the ten-second minimum dwell before
shutdown, and the final Shelly status confirmed the output off at 0 W.

## Requirement-derived physical-test classification (2026-12-13)

The physical ledger was audited to prevent optional experiments from becoming
firmware acceptance criteria. Every HIL acceptance case now carries at least
one explicit normative or `PROJ-` requirement marker. The sole uncontracted
case, a 100 MiB physical-SD upload created for a field-report investigation, is
marked `investigative` and excluded from conformance claims. Three existing HIL
cases received missing markers after their assertions were checked against the
diagnostic-port, controller-snapshot, and live-frame requirements.

The follow-up audit split 19 broad matrix rows at their normative requirement
boundaries so that a portable parser, a physical normal path, and an injected
failure no longer share one inherited status. Stable suffixed evidence anchors
preserve the existing row links while allowing those splits. Examples include
Wi-Fi scan execution versus deterministic result formatting, SoftAP startup
versus persistence-worker failures, BLUFI security versus its diagnostic
capture, update recovery versus error arbitration, and wall-clock query versus
physical setting side effects.

The resulting matrix contains 86 `Skipped` rows. Each has an individual reason
in the skip ledger, and the status remains explicitly non-passing: it does not
claim electrical or machine-level conformance. The remaining active backlog is
19 `Partial` rows with a concrete firmware-relevant residual and 11 `Pending
fixture` rows without qualifying physical evidence. They are grouped into
ordinary current-Z1 interaction and normal external radio/network observation.

HW-001 was clarified to require at least 8 MiB of flash rather than exactly
8 MiB. Retained boot evidence and `sdkconfig.defaults` agree that the
production Z1 uses a 16 MiB device, so the hardware exceeds that minimum. The
row is therefore closed as `Yes` rather than remaining an artificial physical
test blocker.

All 11 `Not required` rows have concrete explanations of why the requirement is
a portable or static contract without an additional physical boundary. A
documentation validator requires automated verification to be `Yes`, rejects
empty, placeholder, or trivially short reasons, and verifies exact one-to-one
coverage of every unresolved and skipped anchor. No target was powered or
exercised for this classification-only audit.

## Recording and retention fixture preparation (2026-12-13)

Requirement-driven review of the remaining fixture backlog found that the
production recording task always derived segment names from the hard-coded
`/videos/session.avi` placeholder. This contradicted REC-003, which retains the
resolved path only when streamed play actually starts. The target now retains
that path under a mutex at the running transition and supplies a copy to the
recording task; closing playback deliberately leaves the recording name source
available for later controller-running segments. The same review found that
the task assumed `/sd/videos` already existed. Segment admission now creates
and validates its parent with mode `0777`; failure prevents the segment without
clearing the recording request, as required by REC-005.

The movement-free physical streamed-play fixture now reads runtime counters
before and after comment-only playback for RUN-033 and RUN-034. A separate
camera case enables recording only around a unique comment-only play file,
waits for inactive segment closure, downloads the resulting source-named AVI,
validates its complete header, JPEG padding, frame count, and `idx1` entries,
retains both coordinate vectors, proves the declared connected axes unchanged,
and removes every unique artifact.

A mock-only retention case creates three timestamp-separated 112 KiB `.avi`
files on the volatile FAT volume. It waits for the production 60-second
retention task, requires only the oldest file to be removed after the volume
crosses 65 percent, verifies that both newer files retain their exact bytes,
and cleans up. This exercises the ESP-IDF FAT usage, directory/stat/unlink, and
FreeRTOS scheduling boundary without filling the machine's physical SD card.

The live ESP32-S3 target build passed with these production changes. A separate
release build selected the normative HW-002 partition table and produced a
`0x16a6c0`-byte application image for the `0x190000`-byte OTA slot, leaving
`0x25940` bytes (9 percent) free. The Python tooling suite passed 102 tests plus
11 subtests, the existing host CTest passed 1/1, and both new HIL modules passed
Python compilation. Neither new HIL
case has run on a target yet, so REC-003 through REC-010, the retention adapter,
and RUN-033 through RUN-034 remain `Pending fixture`. Pure AVI formatting,
retention decisions, and retention-service sequencing were reclassified as
`Not required` for an additional physical step because their hardware boundary
is represented separately. RUN-035 was split to `Skipped` because its remaining
condition requires deterministic persistence-failure injection. HW-002 was
reclassified from misleading development-layout HIL evidence to `Not required`:
its exact release constants are statically verified, while OTA behavior remains
covered separately. The resulting matrix has 8 `Pending fixture`, 87 `Skipped`,
and 15 `Not required` rows. No target was powered, flashed, or exercised during
this preparation.

## Corrected target line reads and physical recording closure (2026-12-13)

The first initialized-camera recording run exposed an LPC alarm with
`ERROR: Invalid number in expression, e`. A temporary UART trace captured the
exact ESP transmit frames before the UART driver and proved that the corruption
already existed in ESP output: the target source adapter supplied arbitrary
129-byte `fread` blocks instead of chunks ending at LF, EOF, or the PLAY-014
limit. `PlayLineReader` consequently normalized parts of adjacent lines as one
logical line. The production POSIX adapter now supplies an LF-bounded read for
streamed play while retaining the existing byte-oriented reads for other file
operations. The normative specification was not changed.

The same investigation found that recording could request a frame before the
first LIVE-010 camera initialization trigger. The production camera adapter now
returns ordinary capture failure while uninitialized rather than calling the
ESP camera driver. The physical pre-initialization case observed repeated
`E:0,1,1` activity, no controller alarm, stable connected XYZ coordinates, and
the permitted absence of a segment. A-axis values remain recorded but are not
used as motion evidence because that optional axis is physically disconnected.

Host CTest, the HIL configuration tests, Python compilation and collection,
and the ESP32-S3 release build passed. The application image was 1,484,768
bytes, left 9 percent of the normative OTA slot free, and had SHA-256
`4c0698ab31a0db9feec92bcb056374cf372fb1e73c117bf78a8a6553b63efef9`.
One approved HTTP OTA upload returned the exact success response; the TCP
service disappearance and return were both observed, and the post-reboot
controller preflight passed.

Fail-first review found zero `FAIL` entries in each final report:

- `build/hil/z1-post-fix-comment-play-512-pass.json` completed 512 lines in
  4.012 seconds (127.6 lines/s), advanced power-on seconds from 57,302 to
  57,307 and play seconds from 1,127 to 1,130, and left connected XYZ stable;
- `build/hil/z1-post-fix-recording-before-camera-init.json` covered the
  uninitialized-camera failure path without disturbing the controller;
- `build/hil/z1-post-fix-recording-initialized-camera.json` created and
  validated one 2,124,824-byte AVI containing 34 indexed 1600x1200 JPEG frames,
  then removed the unique source and recording artifacts;
- `build/hil/z1-controller-running-retained-progress-pass.json` proved the
  REC-002 controller-running alternative after ESP play status was already
  stopped: retained LPC `|P:` plus `M951` produced `E:0,1,1`, and `M952`
  restored `E:0,0,0`.

A separate diagnostic attempt confirmed that `G28.2` propagates `Home` and
returns to `Idle` but does not expose the `|P:` marker that STAT-006 defines as
controller-running. Homing is therefore not an eligible substitute for this
recording condition and no additional machine movement is required for REC-002
coverage. Failed exploratory reports remain under `build/hil/` as diagnostic
history and are not superseded or counted as passing evidence.

After the final run, Z1 mains power was disabled and the Shelly reported the
output off at 0 W.

## Exact TCP WLAN scan and streamed-play ownership closure (2026-12-13)

Requirement-driven review of the remaining `Partial` rows found that the
physical WLAN test stopped after the first response frame. It therefore proved
only that scan progress began, not that the installed target returned the
observation list and terminal response. A direct pre-fix probe also showed that
the implementation emitted the complete 26-byte UTF-8 message while NET-042
requires the exact 21-byte legacy prefix retained by the original firmware.
The command now emits those exact 21 bytes. The HIL exchange waits for the
terminal `0x84` or failure `0x85` frame and validates the prefix, every complete
formatted observation, RSSI order, selection count, size limits, and exact
`ok\r\n` terminator without retaining SSIDs in its report.

The ownership review found three target-composition defects rather than a
specification gap. TCP play reached the controller before ownership was
claimed, so a competing request could leak through. USB prepared local play but
did not forward the accepted command to the controller. Both paths also
released play ownership after a local open failure, contrary to OWN-007. TCP
dispatch now claims synchronously before either sink, the USB path forwards an
accepted play explicitly, and local open failure retains the claim until an
ordinary release condition. Host tests cover accepted and rejected sink
delivery separately from unrelated dual-sink commands.

The first ownership fixture used a successful replacement play during cleanup.
Its test body passed, but cleanup conflicted with PLAY-001's normative retained
descriptor after supersession. The final fixture instead uses unique missing
paths for accepted ownership probes, so it can prove failed-open retention and
disconnect release without weakening production behavior. Earlier reports
named `z1-streamed-play-ownership-20261213.json`,
`z1-streamed-play-ownership-pass-20261213.json`, and
`z1-streamed-play-ownership-final-20261213.json` remain diagnostic FAIL history
and are not counted as passing evidence.

Fail-first review found zero `FAIL` entries in both final reports:

- `build/hil/z1-wlan-tcp-exact-20261213.json` observed nine complete RF scan
  records in 175 formatted bytes, exact `0x83`, `0x83`, `0x84` response types,
  the 21-byte prefix, and the terminal response through the originating TCP
  session;
- `build/hil/z1-streamed-play-ownership-missing-open-20261213.json` proved
  competing-host suppression, simultaneous independent download ownership,
  failed-open claim retention, and two independent owner-disconnect releases.
  The comment-only physical play completed while connected XYZ coordinates
  remained unchanged.

The installed release image was 1,484,736 bytes with SHA-256
`696b5c94b38f3ef2ff83b5825ad9002d3ee36cd4f37cf09acae6d973105a0336` and
left `0x25840` bytes, 9 percent, free in the normative OTA slot. The approved
HTTP OTA returned the exact success response and TCP disappearance and recovery
were observed. No controller firmware was updated. During the final ownership
run, local DNS resolution of `cnc.away` temporarily failed after a power cycle;
the already verified fixed target address `192.168.8.236` was used instead, so
the evidence covers the ESP TCP/controller behavior but does not add DNS
evidence.

After the final ownership run and evidence review, Z1 mains power was disabled
and the Shelly reported the output off at 0 W.

## Default station hostname observation (2026-12-13)

A new read-only HIL case resolves the explicitly declared interface hostname
and requires the already selected target address to occur in its IPv4 records.
The declaration must be the exact normative value `espressif`; an arbitrary
alias such as the installation-specific `cnc.away` cannot satisfy NET-007.
`build/hil/z1-default-hostname-20261213.json` passed with `FAIL=0` and observed
both `192.168.8.119` and `192.168.8.236` for `espressif`, as expected because
two Z1 units are present on the network. The HIL target was explicitly pinned
to `192.168.8.236`, which separately resolved as `cnc.away` and served the
installed community Web UI. The test therefore proves the hostname on the
intended target without treating the duplicate DHCP name as unique identity.
After the observation, Z1 mains power was disabled and the Shelly reported the
output off at 0 W.

## BLUFI diagnostic and target-identity closure (2026-12-13)

Fail-first BLUFI diagnostic runs produced acknowledgements but no matching SD
records. The firmware was not initially at fault in those exchanges: the local
HIL configuration selected BLE identity `MK_Makera_Z1_0274`, while TCP and SD
operations addressed `cnc.away`. A controlled Shelly power correlation, with
the required ten-second dwell in each state, proved that `cnc.away` is the
CoreBluetooth target `34266968-F75B-4DF0-A994-94892D077B57` advertising
`MK_Makera_Z1_4DF0`; the `0274` advertisement remained present while that
machine was off. BLE HIL can now require both the machine name and the
platform-specific address, preventing cross-device evidence when multiple Z1
units advertise. Earlier failed reports remain under `build/hil/` as diagnostic
history and are not counted as passing evidence.

The investigation also found three independent implementation gaps. LOG-001
requires the firmware to create `/sd/.logs` and accept an `EEXIST` creation
race, but the writer previously opened `GeneralInfo.log` without ensuring its
directory. LOG-012 requires informational application diagnostics in release
images, while the release builder selected WARN. The diagnostic capture queue
was also shared by BLE, TCP, and storage tasks without synchronization. The
writer now creates the directory before opening the session, release builds
compile and enable application INFO while retaining the bootloader WARN policy,
and the capture queue uses a nonblocking atomic guard: every producer still
prints, while a contended SD-copy attempt is skipped as LOG-003 requires.
Deterministic host tests cover directory creation, the creation race, true
creation failure, and concurrent producer contention. The physical mirror
sentinel was changed from zero bytes to one newline because the production
download protocol correctly rejects zero-block geometry; this changes only the
fixture representation, not the logging assertion.

The final release application was 1,503,232 bytes (`0x16f000`) with SHA-256
`70b2b95113b3a55bbeaabaa5a113dd6851bf970af84ac2d7b7d7d03106d2eb9c`.
It left `0x21000` bytes, 8 percent, free in the normative `0x190000` OTA slot.
The aggregate update package had SHA-256
`a109c898a6a4c8b7c9c7333480d745a789d09523fd5254e070ac06876fe1e64b`;
the approved HTTP OTA returned its exact success response and TCP disappearance
and recovery were observed.

Fail-first review of
`build/hil/z1-blufi-diagnostics-final-20261213.json` found zero `FAIL` entries
and two passing cases. On the explicitly bound target, two invalid negotiation
sessions produced the exact `BLUFI_SEC` records `DH security init done`,
`Invalid negotiate data format`, and `DH security deinit done` in the opt-in SD
mirror. Read-only listing confirmed `/sd/.logs/GeneralInfo.log`; the active file
was not downloaded, so this is existence rather than content evidence. The
temporary `/sd/serial.log` was absent again after cleanup.

Requirement-driven review also closed BWF-040--BWF-042 without inventing
physical cases for every numeric subtype. Physical HIL covers the shared
encrypted wire and product-dispatch boundary through negotiation, provisioning
and connect, status/list/version reports, error and custom-data input, and
ignored unknown control. Deterministic host and target evidence exhaustively
covers subtype routing, including disconnect and mode semantics, while source
review confirms the specified no-op subtypes. Repeating the same physical
envelope for every deterministic dispatch branch would not add a firmware
boundary. No controller firmware was updated and no machine motion was
commanded.

## Recoverable configuration, wall-clock, and SoftAP closure (2026-12-13)

Release commit `3a06cfd` was rebuilt before installation. The raw ESP32
application was 1,503,264 bytes (`0x16f020`) with SHA-256
`ae78bd3a5bf964074da22dd0ef2b21ea0ecc939bec86f8b0abda4334200cf331` and
left `0x20fe0` bytes, 8 percent, free in the `0x190000` OTA slot. The aggregate
package SHA-256 was
`852c6f961026b3b7ea3d25a97571c223003801fb276cf12a8840ea03a7f0675c`.
Only the raw application was installed through `/update`; the exact success
response, service disappearance, and TCP recovery were observed. No controller
firmware or SPIFFS image was installed. Post-OTA identity and controller
integration passed 2/2 with zero `FAIL` entries in
`build/hil/z1-post-ota-identity-3a06cfd.json`, reporting controller `2.3.1c`,
ESP `0.1.13c`, stable idle status, and diagnostics without a motion command.

Three recoverable HIL transactions then passed with zero `FAIL` entries:

- `build/hil/z1-partials-config-3a06cfd.json` verified exact malformed and
  unknown-source replies, retained simultaneous raw-key updates from two TCP
  clients, no residual temporary file, and byte-identical restoration of the
  installed 5,778-byte configuration;
- `build/hil/z1-partials-wall-clock-3a06cfd.json` set Unix second
  1,797,167,007 silently, read back 1,797,167,008, captured the exact
  `APP_FILE` marker, kept the existing first-boot value immutable, and restored
  the previous serial-log representation;
- `build/hil/z1-partials-softap-observer-3a06cfd.json` used the distinct ESP32
  observer at `192.168.8.119` to see the selected target at `192.168.8.236` as
  WPA2-protected, absent after disable, and open after password clear plus
  enable, then restored the original settings and configuration bytes.

The first SoftAP invocation was intentionally retained as
`build/hil/z1-partials-softap-observer-attempt1-skip-3a06cfd.json`: it made no
mutation because the local profile had not declared `Z1_HIL_AP=1`. The explicit
capability was added to the ignored local HIL configuration before the passing
rerun. The external observation closes the command-driven radio transition
residual, while saved-state RF behavior across startup and direct startup
channel observation remain open under APCFG-003--APCFG-004 and NET-004.
After the final run, Z1 mains power was disabled, held off for at least ten
seconds, and the Shelly reported the output off at 0 W.

## Alternative Web UI installation and compatibility (2026-12-13)

The ignored local `webui-alt` source was first built with the default
development layout. Its 1 MiB SPIFFS image was uploaded to the physical Z1,
which runs the release partition table and therefore has a `0x0b0000`-byte web
volume. The `/updateffs` transaction returned its specified success response
and rebooted, but the resulting web volume served only static 404 responses.
This is not a WEBUP-020 failure: that requirement explicitly ignores write
results and performs no partition-bound or filesystem-image validation. The
post-reboot empty volume is consistent with WEB-002 mount-failure formatting,
but no boot-log capture was available to observe the exact mount diagnostic.

Commit `85c156c` was then rebuilt with
`--live --release --alt_webui --build-dir build/webui-alt-release`. The
resulting 720,896-byte `spiffs.bin` selected `partitions.csv` and had SHA-256
`d8b6a9e5360ee30523c8dffdf98d6f2bff1dd72c8a8568366f4c0e83f6cd6308`.
Installation through `/updateffs` passed 1/1 with zero `FAIL` entries in
`build/hil/z1-webui-alt-release-install-85c156c.json`, including the specified
restart and TCP service recovery.

Post-reboot HTTP verification retrieved all 24 actual web resources, totalling
543,960 bytes, with byte-for-byte equality to the ignored local source. The
macOS `.DS_Store` metadata file was intentionally excluded. The index, CSS, and
JavaScript resources returned `text/html`, `text/css`, and
`application/javascript`; `GET /api/config` returned a valid empty settings
array. Seven read-only HTTP, Wi-Fi, static-file, and video-WebSocket cases then
passed with zero skips and zero `FAIL` entries in
`build/hil/z1-webui-alt-release-readonly-85c156c.json`.

The current compatibility boundary remains explicit: port 81 refuses the
alternative bundle's control WebSocket, port 82 `/stream` returns HTTP 404,
and port 82 `/ws_video` accepts the WebSocket upgrade. Subsequent source
inspection established that the default `index.html` identifies itself as
`Tank` and preloads game-oriented health, movement, firing, image, and audio
assets. Only the standalone, unlinked `update.html` is Z1-specific. The bundle
therefore remains useful evidence for static-file and update transport behavior
but is not a suitable machine-control UI reference. Both available
browser-automation paths were unavailable in the host session, so this run adds
no visual-rendering evidence. No application image or controller firmware was
installed, and no motion command was sent. After the final check, Z1 mains
power was disabled, held off for at least ten seconds, and the Shelly reported
the output off at 0 W.

## Raw configuration UI and integrated updates (2026-12-13)

Read-only inspection of the physical Z1 downloaded the 5,778-byte installed
`/sd/config.txt` without printing its values. It contained 84 parsed setting
records and 55 comment or blank records, while the prior namespaced
`GET /api/config` implementation returned an empty settings array. This proved
that the Web UI's `MAINBOARD_` assumption did not represent the installed
configuration.

The API now enumerates raw persisted settings, omits human-readable `#` comment
lines, and updates or appends complete keys through the existing CFG-030 raw
rewrite path. The default Settings tab remains separate from a new firmware/Web
UI tab for `/update` and `/updateffs`. Source-structure tests verify the tab
relationships, persisted parser bounds, explicit multipart fields, progress
transport, and browser confirmation. Host C++ tests and the Python tooling suite
passed, and a clean release-target build produced both application and SPIFFS
images with the application retaining 8% of its smallest OTA slot. The revised
images were not installed in this source/build-only stage, so no target-runtime
or visual claim is made here.

After explicit approval, application image
`7834701d04cad72ac649173fa475f25ced0aa357a14cd12a79427126ac31389d`
and release SPIFFS image
`a734271abdac750d8d9db6a4904501a5092bc3018801d2307f47f93884c719d5`
were installed sequentially through `/update` and `/updateffs`. Both endpoints
returned their exact success responses, and the TCP service was observed to
disappear and return after each scheduled restart. The application continued
to report community version `0.1.13c`; after the application update,
`GET /api/config` returned a settings array containing all 84 parsed installed
records instead of the previous empty namespace result.

After the SPIFFS update, `index.html`, `app.css`, and `app.js` matched the
committed source byte for byte. The focused installed-asset HIL passed 1/1 with
zero `FAIL` entries in
`build/hil/z1-config-ui-readonly-40edc57.json`. Browser automation remained
unavailable, and the revision's recoverable configuration mutation was not run
without separate approval. No controller firmware or motion command was sent.
Z1 was then left off for at least ten seconds, and the Shelly reported the
output disabled at 0 W.

With separate approval, the installed 5,778-byte `/sd/config.txt` was first
copied to an ignored local backup with SHA-256
`e0cbda0a3caecf93453fa966cb12cf4850fdc6e544bb77b298be469abc628af2`.
The focused mutation HIL then replaced it with a fixture, enumerated raw keys
while excluding a `#` heading, updated an existing value, retained an unrelated
inline comment, appended a new value containing a space, and rejected a
newline-bearing value. Its `finally` path restored the original bytes.

The run passed 1/1 with zero `FAIL` entries in
`build/hil/z1-config-ui-mutation-40edc57.json`. An independent post-test
download matched the backup byte for byte and by SHA-256; `/sd/config.tmp` and
all three fixture keys were absent, while the API again enumerated 84 settings.
This closes target mutation and restoration for the revision but not visual
browser interaction, which remained unavailable in the session. No motion or
controller update occurred, and Z1 was again left off for at least ten seconds
with the Shelly reporting 0 W.

## Schema-driven settings UI installation (2026-12-13)

Commit `3be39cd` added the compact grouped settings table and an 81-key JSON
schema containing user-facing labels, descriptions, types, units, labeled
fixed values, and source-grounded numeric bounds. Its 720,896-byte release
SPIFFS image had SHA-256
`1dceb372ae25466d322ed683a8c573f13c213ec44a14190874e61034acaa93c1`.
After explicit approval, only that web-volume image was installed through
`/updateffs`; the exact success response and controller-TCP disappearance and
return passed 1/1 with zero `FAIL` entries in
`build/hil/z1-settings-schema-install-3be39cd.json`.

The first installed-asset run exposed an incorrect test expectation rather
than a target defect. The server returned `application/javascript` for
`settings-schema.json`, as required by WEB-012 because its ordered substring
rule matches `.js` within `.json`. The retained
`build/hil/z1-settings-schema-assets-attempt1-fail-3be39cd.json` records that
finding. After correcting only the HIL expectation, the final read-only run
passed 1/1 with zero `FAIL` entries in
`build/hil/z1-settings-schema-assets-3be39cd.json`.

Installed `index.html`, `app.css`, `app.js`, and `settings-schema.json` then
matched the commit byte for byte. The live configuration API returned 84
records representing 81 unique keys; the three additional records were
existing duplicates of `COORDINATE.ANCHOR1_X`, `COORDINATE.ANCHOR1_Y`, and
`WIFI.MACHINE_NAME`. The schema covered all 81 unique keys with no unknown
key. No configuration value, application image, controller firmware, or motion
command was changed. Automated visual interaction remains unverified, and Z1
was deliberately left powered for user inspection.

## Raw-file API and update recovery closure (2026-12-13)

The raw editor was extended with byte-preserving `GET /api/config/raw` and
validated full-file `POST /api/config/raw` behavior. Validation reuses the SD
configuration parser and additionally rejects physical lines that would be
ignored, split, or truncated. The main HTTP listener now explicitly reserves
ten handler slots for all ten routes; the video listener reserves two. The
ESP32 aggregate validator now reads the checksum from the final byte of the
next 16-byte-aligned ESP-IDF image block rather than from padding immediately
after the last segment.

The final release application was 1,503,776 bytes with 8 percent of the
smallest OTA partition free. Its SHA-256 was
`a3ff149c92e95af4f50a752c21dca27bd5cb96cbc1eef4b0f7d4051ef45ab818`;
the app-only aggregate was
`9b8592a3c952789a239b37d9f563aa7e4abaa60c1d62b8293433b69d29bff077`;
and the 720,896-byte SPIFFS image was
`2c8bda39feef773e9f713b9794829b634ce6ac0a3578d49a537d8cf399841160`.
The complete host C++ suite, 112 Python tooling tests, 95 Python subtests, and
the release ESP32-S3 build passed.

Retained preliminary reports preserve two source-grounded defects and one
fixture transport race. The first SPIFFS uploads in
`build/hil/z1-raw-config-spiffs-install-a50f93a.json` and
`build/hil/z1-raw-config-spiffs-install-post-capacity-fix-295e7f2.json`
failed because the installed application had exhausted ESP-IDF's default URI
handler capacity, leaving `/updateffs` unregistered. The ordinary aggregate in
`build/hil/z1-aggregate-app-recovery-295e7f2.json` was then rejected because
the installed validator treated the first post-segment padding byte as the
checksum. ESP-IDF source inspection and a portable regression test established
the aligned checksum layout.

An ignored executable-equivalent bridge image retained the valid aligned
checksum and appended SHA-256 while duplicating the checksum into legacy
padding. It allowed the corrected validator and route capacity to be installed
without changing executable segment bytes. The target rebooted and consumed
the package, but
`build/hil/z1-aggregate-app-recovery-bridge-ec87ed4.json` retained a `FAIL`
because the first file query immediately after observed recovery received a
TCP reset. A fresh client then proved the package absent and the corrected
application active. The HIL fixture now retries only those bounded post-reboot
transport failures; a present package or unexpected target error still fails
immediately.

The final ordinary artifacts produced five independent reports with zero
`FAIL` entries:

- `build/hil/z1-raw-config-spiffs-install-recovered-ec87ed4.json` installed the
  release web volume and observed the specified reboot;
- `build/hil/z1-raw-config-app-reinstall-ec87ed4.json` installed the ordinary
  release application through `/update`;
- `build/hil/z1-config-ui-readonly-ec87ed4.json` verified the installed UI and
  legacy MIME behavior;
- `build/hil/z1-config-ui-mutation-ec87ed4.json` exercised raw validation,
  structured saves, duplicate convergence, comment retention, and restoration;
- `build/hil/z1-aggregate-app-recovery-ec87ed4.json` uploaded and installed the
  ordinary app-only aggregate, observed outage and recovery, and proved exact
  removal of `/sd/firmware.bin` through a fresh connection.

After the final reboots, all four served Web UI resources matched their source
files byte for byte. The restored 5,778-byte `/sd/config.txt` still matched its
pre-test SHA-256
`e0cbda0a3caecf93453fa966cb12cf4850fdc6e544bb77b298be469abc628af2`;
`/sd/config.tmp` and all fixture keys were absent. Browser automation remained
unavailable, so this adds no visual interaction evidence. No motion command or
controller update was sent. Z1 remained powered at the user's request for
manual inspection.

## Source-ordered settings UI installation (2026-12-13)

Commit `2a156a6` represented the headings and key order from the installed
`config.txt` in schema version 3. It added 15 source-ordered sections, Machine
Settings subgroup headings, and a default-off Advanced mode covering exactly
the 61 keys between the source `Advanced Settings` and
`Other settings for future use` headings. Toggling Advanced mode changes
visibility without rebuilding rows or discarding dirty edits.

After explicit approval, only the 720,896-byte release SPIFFS image was
installed. Its SHA-256 was
`98ac380602f6bf99113da9a6e677fa13cc9683ec4d6321ffa6b3e43c67536809`.
Installation, reboot, mount, and a subsequent read-only asset check passed with
zero `FAIL` entries in
`build/hil/z1-config-sections-spiffs-install-2a156a6.json` and
`build/hil/z1-config-sections-readonly-2a156a6.json`.

The running target served `index.html`, `app.css`, `app.js`, and
`settings-schema.json` byte for byte from the corresponding source files. The
live schema reported version 3, 15 sections, 81 unique definitions, and 61
advanced definitions. The read-only configuration API returned 81 records and
81 unique keys. No configuration POST, application image, controller firmware,
or motion command was issued. Browser automation remained unavailable, so the
run adds target-runtime asset and API evidence but no visual interaction
evidence. After the target had remained on for more than ten seconds, the
Shelly outlet was switched off and left off for at least ten seconds; its final
status reported `output=false` and 0.0 W.

## Community Controller version compatibility correction (2026-12-13)

Source inspection found that the combined `version` response used packet type
`0x83`, while STAT-009 requires type `0x90`. The installed Community
Controller treats `0x83` as a file-transfer `LOAD_CHUNK` and `0x90` as a normal
console line. Its version expression accepts the controller prefix `2.3.1c`
from the complete community identity `2.3.1c.0.1.13c`; the community marker was
therefore not the compatibility fault. Commit `2aa5916` corrected the response
type and changed deterministic and HIL expectations to reject the former
`0x83` behavior.

The live release aggregate was 1,509,104 bytes with SHA-256
`bc92a30b9534754ee7d14ad8e9f103c4937e02d67c695a54ddd961d36d07ab90`.
After the user installed it and observed target recovery, the focused read-only
TCP report `build/hil/z1-version-console-2aa5916.json` recorded zero `FAIL`, one
`PASS`, and no skips while requiring the type-`0x90` combined version response,
idle status, and diagnostic data. The Community Controller log then recorded
both `model = Z1, 3, 1, 0` and `version = 2.3.1c.0.1.13c`.

The user additionally confirmed that jogging moved the physical machine again,
and the client log recorded the corresponding jog commands. This is manual
machine-behavior evidence for the restored end-to-end command path; the focused
HIL run itself remained read-only and did not issue motion commands.

## LPC query starvation after rejected firmware-transfer requests (2026-12-14)

The first implementation of a transfer barrier in commit `8784bc7` treated
every received C/D/E-family frame as an active transfer. A physical trace
showed the LPC repeatedly requesting C1 and the ESP32 correctly replying C5
because `/sd/lpc1768.bin` was absent. The barrier nevertheless remained set,
so no subsequent A1 `?` or A2 `diagnose\n` query was emitted and the Web
status remained unavailable. This was an ESP32 scheduling defect, not a
protocol requirement: ROUTE-017 suppresses ordinary forwarding only while a
transfer consumer is actually active, and LPC-001/LPC-002 require the
independent periodic query schedules to continue otherwise.

Commit `bc5796e` removed the speculative barrier and retained the source-grounded
consumer-owned transfer suppression. Host CMake/CTest, the Python tooling
suite, and the release target build passed. The corrected release image was
installed through `/update`; the target reported the new boot identifier after
the expected ESP32 restart.

The follow-up implementation adds a bounded admission guard around the
consumer-owned inbox check. A queued C/D/E frame may suppress periodic queries
for at most 100 ms while its consumer is expected to dequeue it; if that does
not happen, periodic queries are released and one warning is emitted. A
transfer that is actually active remains governed by its existing state machine
and timeout rules. Host regression tests cover the normal, timeout, active, and
recovery paths, and the release ESP32-S3 target build passed. No additional
physical installation is claimed for this guard.

For physical recovery, the Shelly outlet was held off for 12 seconds and on
for 20 seconds. The target then reported `connected:true`, completed its
normal `Home` transition, and returned stable `Idle` status in five consecutive
read-only `/api/machine` observations. The responses included live machine and
work coordinates plus `coordinate_system:"G54"`. `/sd/lpc1768.bin` was absent,
so no staged LPC update reset was involved. The temporary
`/sd/uart-trace.enable` sentinel was removed after the observation. This is
target-runtime and physical-machine recovery evidence; no motion command was
issued by this validation.

## Physical streamed-play goto trace (2026-12-14)

After the physical Z1 had been homed, a 3,000-line comment-only file was
started and suspended. The Community LPC then issued `0xf6` for `goto 2` and
the ESP32 completed the production streamed-play scan. The opt-in raw UART
trace recorded LPC RX `e97700000002` and ESP TX
`e9770000000200000054`: identifier `0xe977`, target logical line `2`, and
`0x54` (84) accumulated scan bytes. The host resumed and aborted the
movement-free fixture, then removed the trace sentinel and temporary file.

The focused evidence artifact is
`build/hil/z1-play-goto-physical-706a099.json`. A preceding attempt exposed
that a literal backslash-n fixture is one long line; it was discarded and the
successful run used actual LF delimiters. The required homing cycle was the
only machine movement, and the Shelly outlet was power-cycled for cleanup and
left off afterward.

## Remaining direct-fixture validation (2026-12-14)

The focused physical run passed the direct Web UI asset, controller-model, and
reversible configuration API checks. Browser visual/accessibility evidence and
full action-row behavior remain open under `PROJ-WEBUI-001`.

The three remaining update-diagnostic fixtures were exercised without writing
an application image. A valid aggregate header with a one-byte invalid ESP
image produced the complete DIAG-030 header record. An oversized structurally
valid image failed `esp_ota_begin` with `0x104`, persisted phase 3, and after a
controlled Shelly power cycle produced the DIAG-031 `OTA-NVS (phase=3)` record.
An absent aggregate produced the DIAG-042 FAT-stat and open-failure records.
The recovery aggregate and persisted phase were cleared with a non-flashing
invalid aggregate afterward.

RUN-031 was exercised by clearing `first_boot`, observing `sys-time` as null,
setting the clock, observing the first-boot value return, and confirming that
a later successful time command did not update it. The prior observable minute
and wall-clock value were restored. The exact underlying seconds are not
exposed by the public `sys-time` response, so the evidence is limited to the
normative observable minute representation.

The physical REC-021--REC-024 adapter fixture was intentionally not run. The
production SD already contains user AVI files, and crossing the 65-percent
threshold would require multi-gigabyte writes while allowing the retention
worker to delete the oldest files. The safe mock-HIL retention evidence remains
the conformance boundary until a disposable card or equivalent fixture exists.

The focused report is
`build/hil/z1-six-direct-physical-20261214.json`; it contains five PASS entries,
one safety SKIP, and zero FAIL entries. During fixture preparation the existing
393,211-byte `/sd/serial.log` was replaced by a diagnostic sentinel; its exact
original contents were not recoverable after the transfer session failed. The
file now contains the new diagnostic capture and remains explicitly identified
as altered test state.
