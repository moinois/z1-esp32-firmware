# Controller command safety

This inventory records the source review used to select physical controller
integration tests. It is not a general permission list: a command remains
excluded from unattended HIL unless a test has an explicit safety gate and a
bounded expected result.

## Reviewed controller source

The review targets tag `2.3.1c` in the sibling
`CarveraCommunityFirmware` repository, commit
`c72dba5cde77da649d8560242b24ff0a352ed845`. The local `Dev` checkout was also
fast-forwarded to `origin/Dev` at `33ce6c59818cfcd80cffb2813218cb1ce237ac30`,
but the installed controller identifies itself as `2.3.1c`, so the tag is the
normative runtime comparison point.

Relevant source paths at that tag are:

- `src/modules/communication/GcodeDispatch.cpp` for G-code parsing and `M115`;
- `src/modules/robot/Robot.cpp` for `M114` position reporting;
- `src/modules/tools/endstops/Endstops.cpp` for `G28.*`, homing, and `M119`;
- `src/modules/utils/simpleshell/SimpleShell.cpp` for `$` commands and shell
  queries;
- `src/modules/utils/player/Player.cpp` for automatic boot homing;
- `src/libs/Kernel.cpp` for GRBL mode and status-state composition;
- `src/config_z1.default` for the Z1 motion and protocol defaults.

## ESP integration stimuli

The purpose of this review is ESP32 integration safety, not LPC firmware
conformance. The continuing physical suite uses only the commands needed to
exercise ESP-owned framing, routing, composition, and status behavior.

| Command | Why the ESP suite uses it | ESP-owned assertion |
|---|---|---|
| `?` | Requests the ESP's retained controller-status snapshot | Structured state, finite `MPos`/`WPos`, ESP status trailer |
| `version` | Prints the controller build string | Combined controller/ESP version identity |
| `diagnose` | Reads controller diagnostics and input state | Structured diagnostic with controller-connected and RSSI fields |
| `M114.2` | Safe representative ordinary LPC request | A controller response traverses the transparent ESP command path and the following ESP-composed status remains `Idle` |

An exploratory 2026-12-13 run also issued `M119`, `G28.6`, `M115`, `$G`, and
`$#` after source review and observed a stable `Idle` after each. Those results
showed that the installed ESP could carry several ordinary responses, but they
are not LPC conformance evidence and are intentionally not retained as separate
regression cases. More LPC commands should be added only when an ESP requirement
needs a distinct routing, framing, ownership, or response-shape stimulus.

## Homing and other motion

The controller is built as CNC, so `Kernel` defaults to GRBL mode. In that
mode:

- `G28` goes to the configured clearance position; it is movement, not homing.
- `G28.2` runs the homing cycle. Axis letters restrict the cycle; no axis
  letters home every configured homing axis.
- `$H` clears an existing halt before issuing `G28.2`. It is therefore broader
  and less fail-closed than direct `G28.2`.
- automatic boot homing defaults on and invokes `$H` from `Player`.
- `Kernel::get_state()` returns `Home` while the endstop module reports an
  active homing cycle and returns `Idle` after the conveyor and spindle are
  idle.

The gated physical motion test consequently sends direct `G28.2` only after
three verified `Idle` samples. It must observe `Home`, reject `Alarm`, then
observe three consecutive `Idle` samples and the command completion. The
permission `Z1_ALLOW_MOTION=1` is invocation-only and cannot be stored in the
HIL configuration file. This tests ESP status propagation; it does not validate
the LPC homing sequence, endstop logic, or motion accuracy.

This propagation is deliberately request-driven. Under `ROUTE-002`, LPC type
`0x81` status frames are retained by the ESP and are not broadcast directly.
Each client `?` request selects the newest pending snapshot under `STAT-001`
through `STAT-004`; the ESP then appends its own fields and returns type `0x81`
under `STAT-005`. Observing `Home` and then `Idle` through a separate status
client therefore exercises LPC reception, snapshot retention, local status
composition, and addressed client delivery.

The following families are excluded from read-only HIL because source review
shows physical action or machine-state mutation:

- `G0`/`G1`/`G2`/`G3`, `$J`, `G28`, `G28.2`, probing commands, tool changes,
  and endstop-repeatability tests move one or more axes;
- `M3`/`M4` and spindle calibration/check routines rotate the spindle;
- coolant, vacuum, fan, light, laser, and general switch commands drive
  outputs even when no axis moves;
- modal, WCS, offset, feed/speed, tool, endstop-enable, hold/resume, sleep,
  reset, and emergency-stop commands change controller state or persistence.

## Evidence boundary

Source inspection proves the selected handlers' intended code paths. Host
tests prove HIL gating and response parsing. Only a passing run against the
installed Z1 proves ESP-to-controller routing, live response shape, homing
status visibility, or machine behavior. A failed reachability preflight sends
no controller command and provides no physical evidence.
