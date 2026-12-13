# Hardware-in-the-loop testing

This document describes the current HIL fixture coverage and how to run it.
Chronological investigation notes and superseded results are retained in the
[HIL evidence history](hardware-testing-history.md), not mixed into the current
status.

A physical `PASS` is conformance evidence only for the declared fixture and
firmware image. A mock pass verifies target composition and error handling, but
never substitutes for electrical, timing, media, RF, or sensor conformance.

Every HIL acceptance case names the normative specification requirement or an
explicitly approved `PROJ-` requirement that it verifies. A case without such a
contract is marked `investigative` and remains outside conformance reporting;
the suite does not add acceptance cases merely because a behavior is easy to
exercise. Normative physical boundaries that require external equipment or
fault injection are recorded as `Skipped` in the
[physical skip ledger](physical-verification-skips.md), not treated as passes.

## Current fixture coverage

| Area | Current physical evidence | Remaining physical evidence |
|---|---|---|
| Native USB | Descriptor and endpoint identity, framed requests, large file transfer, repeated reset/re-enumeration, OTA lifecycle, and two cable unplug/replug cycles without restarting ESP, Wi-Fi, or controller | Forced endpoint stall, saturation, and electrical fault injection |
| TCP, HTTP, and Wi-Fi | Four-client capacity, overflow and slot reuse, fragmentation, discovery, scans, diagnostics, static/API traffic, interrupted requests, credential persistence, and concurrent USB load | Long RF-loss, coexistence, and resource-endurance runs |
| BLE and BLUFI | Machine-name advertising, GATT lifecycle, wire errors, DH/AES/CRC security, fragmentation, encrypted provisioning, concurrency, and post-OTA advertising recovery | Long RF coexistence and repeated provisioning endurance |
| SD and configuration | Physical listing, configuration download/MD5, recoverable unique-name mutations, card removal/reinsertion, USB/TCP equality, and mock FAT fault paths | The implemented 65-percent periodic mock-retention case needs a target run; injected physical FAT/media failures and long write endurance remain outside it |
| Controller and UART | Physical version, status, diagnostics, one representative ordinary LPC response, repeated and concurrent reads, homing-state propagation, completed controller firmware/configuration transfers, corrected LF-bounded streamed-play completion, and isolated controller-running recording status; all transfer error families through the controller mock | Electrical/timing faults, forced UART failures, and physical transfer error injection |
| Camera and preview | Physical OV3660 JPEG streaming, reconnect/successor sessions, concurrent transports, indexed AVI preview from physical SD, pre-initialization capture safety, and movement-free source-named AVI recording with real frames | Long recording and thermal/resource endurance |
| OTA and persistence | Direct OTA across both partitions, rollback, receive-timeout recovery, SPIFFS replacement, identity/counter/Wi-Fi persistence, and mock NVS failures | Aggregate package with physical controller payload and repeated power-loss/endurance scenarios |
| Web interface | Physical SPIFFS installation, assets, MIME types, configuration/diagnostics APIs, persistence, and error paths | Cross-browser visual and accessibility verification |
| CANopen | Portable protocol, dictionary, SDO/PDO, heartbeat, error, M942, and target TWAI composition | Active CAN peer, bus timing, electrical levels, arbitration, and fault injection |
| Diagnostics and heartbeat | Physical healthy-boot capture where a COM fixture exists, SD log mirroring, reset-reason diagnostics, and target heartbeat composition | Z1 has no non-invasive COM fixture; GPIO0 level and one-second accuracy require a probe |

The implementation status and exact remaining gaps are summarized in
[requirements.md](requirements.md). Tests grouped by specification section are
listed in [test-traceability.md](test-traceability.md).

## Local configuration

Copy the tracked template once and keep the resulting local file private:

```sh
cp hil-config.example.env hil-config.env
```

Pytest automatically loads `hil-config.env` from the repository root before it
collects hardware tests. This is the single place for the target address,
transport selection, declared physical fixtures, compiled mock profile,
credentials, and test assets. The file is ignored by Git because it may contain
network credentials or host-specific paths. An explicitly exported environment
variable overrides the matching file entry for one run. Set `Z1_HIL_CONFIG` to
use a different file.

The loader accepts only the documented `Z1_HIL_*` keys and never executes file
content. It rejects `Z1_ALLOW_MOTION`, `Z1_ALLOW_MUTATION`,
`Z1_ALLOW_DESTRUCTIVE`, and `Z1_RUN_LARGE_FILE_UPLOAD`: these safety
permissions must remain explicit on the individual command that has been
reviewed and authorized.

Keep generated target artifacts below the repository's ignored `build/`
directory. Use a named child per profile, such as `build/release-community/`
or `build/dev-mock-all/`, and write hardware reports below `build/hil/`. This
keeps parallel builds distinguishable and makes complete cleanup possible from
one known directory.

`Z1_HIL_CONNECTED_AXES` declares which of `XYZAB` are physically connected on
the selected machine. Movement-free playback records all five reported values
but requires exact before/after stability only for the declared axes. This is
required because optional disconnected rotary channels are not physical-motion
evidence.

`Z1_HIL_PLAY_LINE_COUNT` selects the positive number of comment-only lines in
the physical streamed-play case. Its default is 512 so the physical runtime
case spans at least one whole machine-time second on the reference Z1. Larger
values are useful for explicit throughput investigations but lengthen a
mutating machine test.

## Fixture profiles

### Physical Makera Z1

The available Z1 exposes native USB, Wi-Fi, BLE, SD, controller UART, and an
OV3660 camera. It has no non-invasive diagnostic COM connection and currently
has no active CAN peer. Use the physical declarations only when those devices
are actually installed. For example, set these entries in `hil-config.env`:

```dotenv
Z1_HIL_SD=1
Z1_HIL_CAMERA=1
Z1_HIL_CONTROLLER=1
Z1_HIL_BLE=1
```

When a Shelly controls Z1 mains power, keep the output in its current state for
at least ten seconds before every transition. In particular, leave the machine
on for at least ten seconds before switching it off and leave it off for at
least ten seconds before switching it on. This minimum dwell applies even when
the next test is ready sooner.

Then run:

```sh
python3 -m pytest tests/hardware -m "hardware and not mutating and not destructive"
```

The target IP is discovered from UDP port 3333. Set `Z1_HIL_HOST` to a hostname
or address when automatic discovery is unavailable or when the
transport-neutral protocol tests must use TCP. Native USB is identified by
VID:PID `303a:4002`.

When more than one Z1 advertises over BLE, set both `Z1_HIL_MACHINE_NAME` and
`Z1_HIL_BLE_ADDRESS`. The latter is a platform-specific Bleak address (a
CoreBluetooth UUID on macOS) and prevents BLE operations from being combined
with TCP or SD evidence from another machine. Establish the binding with a
controlled power correlation before recording physical evidence.

An explicitly configured hostname is resolved once at session startup and the
resulting IPv4 address is retained for that run. Later tests therefore continue
to address the same selected device even if the host resolver is briefly
unavailable during a physical Wi-Fi scan.

Tests that verify framed commands, file transfer, controller integration,
configuration, or persistence request the transport-neutral `protocol_client`.
Select TCP explicitly without probing native USB:

```dotenv
Z1_HIL_HOST=z1-test.local
Z1_HIL_TRANSPORT=tcp
```

```sh
python3 -m pytest tests/hardware -m "hardware and not usb"
```

`Z1_HIL_TRANSPORT=auto` is the default. It prefers TCP when `Z1_HIL_HOST` is
set, otherwise uses an available native USB device and finally falls back to
TCP discovery. `tcp` and `usb` force the corresponding path. Tests marked
`usb` bypass this selection because their assertion covers USB identity,
framing, reset/re-enumeration, fault survival, or simultaneous USB/TCP use.

### Development board with mocks

Mocks can independently replace SD, camera, controller, NVS, and selected
network fault boundaries. Live USB, Wi-Fi, and BLE may remain enabled while the
other adapters are mocked. Declare exactly the flashed profile in
`hil-config.env` so reports cannot confuse simulator evidence with physical
evidence:

```dotenv
Z1_HIL_MOCK_SD=1
Z1_HIL_MOCK_CAMERA=1
Z1_HIL_MOCK_CONTROLLER=1
Z1_HIL_BLE=1
```

```sh
python3 -m pytest tests/hardware \
  -m "hardware and not mutating and not destructive"
```

Mock selection is a build-time property. Environment variables only describe
the already flashed image; they do not enable mocks in live firmware.

## Safety and isolation

| Marker | Default | Permission |
|---|---|---|
| `readonly` | Enabled when its fixture is detected | Queries and observation only |
| `motion` | Disabled | Requires `Z1_ALLOW_MOTION=1`; currently reserved for source-reviewed direct `G28.2` homing from verified `Idle` |
| `mutating` | Disabled | Requires `Z1_ALLOW_MUTATION=1`; tests must restore or remove their unique data |
| `large_file` | Disabled | Requires `Z1_RUN_LARGE_FILE_UPLOAD=1`; reserved for long-running physical-SD capacity checks |
| `investigative` | Outside conformance | Requires an explicit research purpose and no conformance claim |
| `destructive` | Disabled | Requires `Z1_ALLOW_DESTRUCTIVE=1` and a documented recovery image/path |

Device detection grants permission only for read-only cases. The suite never
infers permission to flash, erase, replace firmware, change credentials, or
write physical media.

Reset-sensitive BLE and USB cases must run in isolated processes. Use the
orchestrator for a complete ordered run:

```sh
python3 tools/run_hil_isolated.py
```

It runs read-only work before mutating and destructive groups, isolates BLE
nodes, serializes USB reset/disconnect cases, waits for every process to finish,
and applies per-test timeouts. Do not start concurrent HIL processes against
the same USB interface or target.

## Running focused suites

Install host dependencies:

```sh
python3 -m pip install -r requirements-hil.txt
```

Common selections:

```sh
# All currently available read-only fixtures
python3 -m pytest tests/hardware \
  -m "hardware and not mutating and not destructive"

# Native USB only
python3 -m pytest tests/hardware/test_usb.py -q

# Physical controller reads through the configured TCP target
Z1_HIL_TRANSPORT=tcp Z1_HIL_CONTROLLER=1 \
python3 -m pytest tests/hardware/test_physical_controller.py -v \
  --hil-report build/hil-lpc-readonly.json

# Explicit physical homing after source review and machine-area inspection
Z1_ALLOW_MOTION=1 Z1_HIL_TRANSPORT=tcp Z1_HIL_CONTROLLER=1 \
python3 -m pytest \
  tests/hardware/test_physical_controller.py::test_physical_controller_homing_exposes_home_then_idle_status \
  -v --hil-report build/hil-lpc-homing.json

# Recoverable mutations
Z1_ALLOW_MUTATION=1 python3 -m pytest tests/hardware -m mutating

# Movement-free streamed-play, recording, and controller-running status
Z1_ALLOW_MUTATION=1 python3 -m pytest \
  tests/hardware/test_physical_streamed_play.py -v \
  --hil-report build/hil/z1-physical-streamed-play.json

# Non-conformance investigation of a reported large-upload boundary
Z1_ALLOW_MUTATION=1 Z1_RUN_LARGE_FILE_UPLOAD=1 \
python3 -m pytest tests/hardware/test_large_file_upload.py -v

# Explicitly destructive OTA checks using configured image paths
Z1_ALLOW_DESTRUCTIVE=1 \
python3 -m pytest tests/hardware/test_ota.py
```

Write a machine-readable report with:

```sh
python3 -m pytest tests/hardware --hil-report build/hil-results.json
```

Review the generated JSON by filtering for `FAIL` before interpreting any
other status or a later report:

```sh
python3 tools/check_hil_report.py build/hil-results.json
```

The command lists failed test IDs first and exits nonzero when at least one
`status == "FAIL"` entry exists. Inspect those entries' `detail` fields before
classifying their cause. A later clean report does not alter an earlier report;
each retained JSON file remains independent audit evidence.

Tests using the `hil_evidence` fixture add their raw observations to the same
report. The physical controller suite records request and response frame types,
payloads in hexadecimal and ASCII, and elapsed time per read.

Report vocabulary:

- `PASS`: the declared fixture executed and matched the assertion;
- `FAIL`: the declared fixture executed and behavior was wrong;
- `SKIP`: capability, permission, or fixture was unavailable.

Only a reviewed `PASS` may update physical evidence in
[requirements.md](requirements.md).

## Configuration keys

All `Z1_HIL_*` entries below may be kept in `hil-config.env` or supplied as
process environment overrides. The safety permissions in the final four rows
are process-only and are rejected if placed in the file.

| Variable | Meaning |
|---|---|
| `Z1_HIL_CONFIG` | Optional path to an alternative configuration file; process environment only |
| `Z1_HIL_HOST` | Optional target hostname or address; otherwise UDP discovery is used |
| `Z1_HIL_INTERFACE_HOSTNAME` | Declares that host DNS/DHCP observation is available for the exact normative station hostname `espressif` |
| `Z1_HIL_TRANSPORT` | `auto` (default), `tcp`, or `usb` for transport-neutral framed-protocol tests |
| `Z1_HIL_COMMUNITY_VERSION` | Optional `1` or `0` override when the installed build differs from `VERSION_COMMUNITY` |
| `Z1_HIL_SERIAL` | Diagnostic serial device when a real COM fixture exists |
| `Z1_HIL_SD`, `Z1_HIL_CAMERA`, `Z1_HIL_CONTROLLER`, `Z1_HIL_CAN`, `Z1_HIL_BLE` | Declares installed physical fixtures |
| `Z1_HIL_MOCK_SD`, `Z1_HIL_MOCK_CAMERA`, `Z1_HIL_MOCK_CONTROLLER`, `Z1_HIL_MOCK_NETWORK`, `Z1_HIL_MOCK_NVS` | Declares mock adapters in the flashed build |
| `Z1_HIL_MACHINE_NAME` | Configured machine name; BLE identity tests expect the normative `MK_` prefix plus this value |
| `Z1_HIL_BLE_ADDRESS` | Optional platform-specific Bleak address that binds BLE to the selected physical target when multiple Z1 units advertise |
| `Z1_HIL_AP` | Declares that SoftAP behavior may be exercised by the selected tests |
| `Z1_HIL_WIFI_OBSERVER_HOST` | Separate ESP32 firmware endpoint used only to scan the selected target's SoftAP visibility and authentication; it must resolve to a different address than `Z1_HIL_HOST` |
| `Z1_HIL_USB` | `1` declares that native USB belongs to the selected target; `0` excludes another attached Z1-class device |
| `Z1_HIL_WIFI_SSID`, `Z1_HIL_WIFI_PASSWORD` | Recovery-safe credentials for explicitly mutating provisioning tests |
| `Z1_HIL_OTA_IMAGE` | Valid raw application image used by destructive OTA cases |
| `Z1_HIL_UPDATE_PACKAGE` | Valid app-only aggregate used by destructive TCP/SD recovery installation |
| `Z1_HIL_SPIFFS_IMAGE` | Valid SPIFFS image used by destructive `/updateffs` cases |
| `Z1_HIL_PREVIEW_FILE` | Existing AVI below `/sd/videos` for physical preview |
| `Z1_HIL_STATIC_ASSET`, `Z1_HIL_STATIC_ASSET_TIMEOUT` | Optional private large web asset and bounded timeout |
| `Z1_HIL_LARGE_UPLOAD_BYTES` | Optional byte count of at least 100 MiB; defaults to 100 MiB |
| `Z1_HIL_USB_RESET` | Explicitly permits recoverable native USB reset cases |
| `Z1_ALLOW_MOTION` | Enables reviewed axis-motion cases when set to `1` |
| `Z1_ALLOW_MUTATION` | Enables recoverable mutations when set to `1` |
| `Z1_RUN_LARGE_FILE_UPLOAD` | Explicitly enables the long-running physical-SD upload check when set to `1` |
| `Z1_ALLOW_DESTRUCTIVE` | Enables firmware/partition replacement when set to `1` |

## Evidence by area

### USB and host transports

Native USB read-only HIL verifies exact identity and bulk endpoints plus framed
round trips. Stress fixtures cover maximum-size frames, large upload/download,
MD5, partial transfer recovery, repeated bus resets, simultaneous TCP/HTTP, and
worker recovery. On 2026-08-20, release firmware additionally passed two manual
five-second cable unplug/replug cycles. USB re-enumerated without restarting the
ESP, Wi-Fi, controller communication, or machine state.

TCP HIL verifies four stable clients, fifth-client rejection, slot reuse,
fragmented frames, discovery capacity state, and service recovery after mixed
USB/HTTP load. HTTP fixtures cover normative status/body behavior, static
content, WebSockets, diagnostics, configuration APIs, and bounded interruption
recovery.

### Connectivity

Wi-Fi evidence covers station association, address acquisition, scanning,
diagnostics, UDP discovery, persisted credentials, saved SoftAP settings across
reboot with exact restoration, and recovery after OTA.
BLUFI evidence covers advertisement identity, GATT properties, connection
cycles, protocol errors, security negotiation, encrypted fragmented messages,
credential provisioning, and coexistence with USB and HTTP.

These results do not model RF attenuation, interference, access-point failure,
or long-duration coexistence.

### Storage, configuration, and diagnostics

Physical SD tests verify existing data without writing, then separately gated
unique-name mutations verify cleanup and restoration. Card removal/reinsertion
is tested without restarting USB or network services. The mock block device
adds deterministic unmount, full-volume, read, write, and sync failures; those
are target-composition evidence, not physical-media conformance.

A pre-existing `/serial.log` sentinel enables an SD mirror of runtime
diagnostics while UART remains active. It is useful on USB-only machines but
cannot capture boot output before SD mount and does not replace a COM fixture.

### Controller, camera, and CAN

Physical controller tests are read-only by default. They wait for a populated
controller version and three consecutive `Idle` samples before validating the
combined version, aggregate status structure, diagnostics, one source-reviewed
ordinary LPC read as a transparent-routing probe, a read sequence that spans
the UART inactivity window, and four persistent TCP clients reading concurrently.
The separately gated motion case sends direct `G28.2` only from verified
`Idle` and requires observable `Home` followed by stable `Idle`; it deliberately
does not use `$H`, which would also clear an existing controller alarm.
The source analysis and command-by-command safety classification are recorded in
[controller-command-safety.md](controller-command-safety.md).
Transfer-family state machines, timeouts, malformed replies, cancellation,
queue pressure, and UART fragmentation are exercised with the controller mock.

Physical OV3660 tests verify JPEG framing, stream reconnect, successor ownership,
preview, concurrent USB/HTTP/controller traffic, and that an accepted recording
request cannot create an AVI while the physical controller remains idle. Live and control frames are
serialized through the HTTP server task so socket receive/close processing cannot
race an external camera producer. Ten consecutive physical regression passes
(30 cases) verify repeated disconnect, preemption, and cross-service recovery.
Deterministic mock frames cover target error paths but not sensor quality or timing.

CANopen behavior is host-tested and TWAI composition target-built. No physical
CAN conformance is claimed until an active peer can drive traffic and faults.

### Updates and persistence

Destructive evidence covers direct application OTA in both partition
directions, rollback to the previous valid image, delayed-body recovery,
SPIFFS replacement, USB disappearance/re-enumeration, and Wi-Fi/BLE return.
Persistence checks cover serial identity, first-boot/runtime counters, and saved
Wi-Fi credentials across OTA reboot. Aggregate controller-package installation
still needs its physical update fixture.

## Current verification snapshot

The portable suite contains 856 passing C++ tests. The Python tooling suite
contains 58 passing tests. The latest generated portable coverage snapshot is
96.20% lines, 98.52% functions, and 86.69% branches.

The latest reviewed physical Z1 campaign covered USB, Wi-Fi, BLE, SD,
controller, OV3660 camera, preview, SPIFFS, and OTA. Capability-gated COM and CAN
cases remain skips. Counts from individual campaigns belong in generated HIL
reports or the historical archive rather than this current-status document.

## Historical evidence

Detailed dates, intermediate failures, superseded specification behavior,
temporary build paths, and retained report filenames are available in
[hardware-testing-history.md](hardware-testing-history.md). That archive is
useful for diagnosis and provenance, but the tables and area summaries above
are authoritative for current fixture coverage.
