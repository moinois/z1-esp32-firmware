# Physical verification backlog

This document accounts for every unresolved physical-evidence row from
[requirements.md](requirements.md): both `Partial` and `Pending fixture`.
The detailed evidence remains in
[physical-verification-evidence.md](physical-verification-evidence.md); each
entry below links directly to its evidence row.

The audit is requirement-derived. Deterministic portable behavior is not kept
open merely because it can be repeated on hardware. Boundaries requiring fault
injection, electrical instruments, a packet sniffer, disposable state, or
endurance characterization are classified separately in
[physical-verification-skips.md](physical-verification-skips.md).

## Summary

| Actionability | Rows |
|---|---:|
| Existing physical evidence with a firmware-relevant residual | 20 |
| No qualifying physical evidence yet | 11 |

## Current Z1 and ordinary host interaction

These residuals can be exercised with the available machine and ordinary host
interfaces. Mutating tests must retain their existing safety and restoration
gates.

- [CFG-030--CFG-034 configuration updates](physical-verification-evidence.md#phys-050)
- [NET-042--NET-043 host WLAN scan replies](physical-verification-evidence.md#phys-065a)
- [OWN-005--OWN-007 streamed-play ownership](physical-verification-evidence.md#phys-079a)
- [UPD-051, UPD-054 controller-update progress and completion display](physical-verification-evidence.md#phys-106a)
- [RUN-021--RUN-023 wall-clock setting and side effects](physical-verification-evidence.md#phys-112a)
- [RUN-033 streamed-play machine-time counter](physical-verification-evidence.md#phys-113a)
- [RUN-050 aggregated runtime activity status](physical-verification-evidence.md#phys-115)
- [PROJ-WEBUI-001 configuration web interface](physical-verification-evidence.md#phys-148)
- [REC-002 recording eligibility policy](physical-verification-evidence.md#phys-166a)
- [RUN-021--RUN-023 wall-clock set target adapter](physical-verification-evidence.md#phys-180a)
- [NET-030--NET-033 TCP-local WLAN scan](physical-verification-evidence.md#phys-204)
- [REC-001--REC-002 recording request state](physical-verification-evidence.md#phys-213)
- [REC-002 recording condition policy](physical-verification-evidence.md#phys-214)
- [PLAY-019--PLAY-020 streamed-play goto exchange](physical-verification-evidence.md#phys-099)
- [DIAG-030 aggregate header diagnostics](physical-verification-evidence.md#phys-131)
- [DIAG-031 persisted update recovery diagnostics](physical-verification-evidence.md#phys-132)
- [DIAG-042 missing aggregate diagnostics](physical-verification-evidence.md#phys-141)
- [AVI-010--AVI-013 recorded AVI writer](physical-verification-evidence.md#phys-164)
- [REC-003--REC-010 recording segment policy](physical-verification-evidence.md#phys-165)
- [REC-020--REC-024 storage retention policy](physical-verification-evidence.md#phys-167)
- [REC-021--REC-024 storage retention service](physical-verification-evidence.md#phys-168)
- [REC-021--REC-024 filesystem adapter](physical-verification-evidence.md#phys-169)
- [RUN-031 wall-clock first-boot bridge](physical-verification-evidence.md#phys-179)
- [RUN-033--RUN-035 play-state bridge](physical-verification-evidence.md#phys-215)

## Ordinary external radio or network observation

These are firmware-relevant target behaviors, not fault injection. They need a
normal Wi-Fi, DHCP, access-point, or BLE observer in addition to the Z1.

- [NET-004 startup AP channel selection](physical-verification-evidence.md#phys-055)
- [APCFG-003--APCFG-004 saved SoftAP startup application](physical-verification-evidence.md#phys-057a)
- [APCMD-001--APCMD-007 SoftAP commands](physical-verification-evidence.md#phys-058a)
- [NET-007 default hostname](physical-verification-evidence.md#phys-060a)
- [DIAG-044 BLUFI security diagnostics](physical-verification-evidence.md#phys-071a)
- [BWF-040--BWF-042 product control and input subtypes](physical-verification-evidence.md#phys-074)

## Specification or evidence discrepancy

- [HW-001 target, flash, and PSRAM](physical-verification-evidence.md#phys-218) remains open because the authoritative local requirement states 8 MiB flash while the retained boot evidence says 16 MiB. This must be reconciled before the physical status can be closed; the prior invalid `HW-004` link has been removed.
