# Physical verification backlog

This document accounts for every unresolved physical-evidence row from
[requirements.md](requirements.md): both `Partial` and `Pending fixture`.
The detailed evidence remains in
[physical-verification-evidence.md](physical-verification-evidence.md); each
entry below links directly to its evidence row.

The audit is conservative: mock evidence never becomes physical conformance,
and machine-affecting controller/play cases are not grouped with ordinary
recoverable mutations. A `Partial` row already has physical evidence and its
ledger entry names the narrower residual boundary. Re-run this audit whenever
a row changes between `Partial`, `Pending fixture`, `Yes`, or
`Not required`.

## Summary

| Actionability | Rows |
|---|---:|
| Existing physical evidence with a narrower residual boundary | 103 |
| Ready on the current Z1 | 0 |
| Ready through mocks or deterministic testhooks | 12 |
| Needs controlled controller or machine interaction | 21 |
| Needs external instrumentation or hardware | 12 |

## Existing physical evidence with narrower residual boundaries

These rows are not untested. Each has reviewed physical evidence, but remains
`Partial` because its linked ledger entry identifies a narrower boundary such
as deterministic fault injection, endurance, electrical measurement,
immutable state, or controlled machine operation.

- [FRM-001--FRM-016 common framing and recovery](physical-verification-evidence.md#phys-001)
- [USB-007 transmit queue](physical-verification-evidence.md#phys-002)
- [USB-006 receive staging](physical-verification-evidence.md#phys-003)
- [USB-004--USB-005, USB-009--USB-010 protocol activity state](physical-verification-evidence.md#phys-004)
- [USB local serial-number control](physical-verification-evidence.md#phys-015)
- [USB local runtime control](physical-verification-evidence.md#phys-016)
- [USB local filesystem mutations](physical-verification-evidence.md#phys-017)
- [CFG-015--CFG-016 configuration hashes and response limits](physical-verification-evidence.md#phys-020)
- [USB local WLAN scan](physical-verification-evidence.md#phys-021)
- [USB local WLAN connection control](physical-verification-evidence.md#phys-022)
- [ROUTE-013, ROUTE-017 USB host routing](physical-verification-evidence.md#phys-023)
- [HFT-005--HFT-007 start admission and owner mailbox](physical-verification-evidence.md#phys-030)
- [HFTU-001--HFTU-011 host upload](physical-verification-evidence.md#phys-033)
- [HFT-020--HFT-022, HFT-024--HFT-025 upload timing and retries](physical-verification-evidence.md#phys-034)
- [DIAG-028 filesystem command diagnostics](physical-verification-evidence.md#phys-036)
- [FILE-027--FILE-029 MD5 command](physical-verification-evidence.md#phys-041)
- [SD-001--SD-008 SD-card lifecycle and capacity](physical-verification-evidence.md#phys-042)
- [SD-009--SD-010 FAT filename, sector, and lock policy](physical-verification-evidence.md#phys-043)
- [CFG-020--CFG-023 live configuration view](physical-verification-evidence.md#phys-047)
- [CFG-030--CFG-034 configuration updates](physical-verification-evidence.md#phys-050)
- [LOG-007--LOG-013 diagnostic log writer](physical-verification-evidence.md#phys-052)
- [NET-004--NET-005 AP channel selection](physical-verification-evidence.md#phys-055)
- [APCFG-001--APCFG-004 saved SoftAP startup](physical-verification-evidence.md#phys-057)
- [APCFG-005--APCFG-006, APCMD-001--APCMD-007, DIAG-019 SoftAP commands](physical-verification-evidence.md#phys-058)
- [NET-006--NET-007 socket capacity and hostname](physical-verification-evidence.md#phys-060)
- [NET-010--NET-017 saved credentials and automatic retry](physical-verification-evidence.md#phys-061)
- [NET-020--NET-026 manual station lifecycle](physical-verification-evidence.md#phys-063)
- [NET-030--NET-033 Wi-Fi scan policy](physical-verification-evidence.md#phys-064)
- [NET-040--NET-043 host WLAN parsing and scan command](physical-verification-evidence.md#phys-065)
- [DISC-001--DISC-008 UDP discovery](physical-verification-evidence.md#phys-067)
- [BWF-001--BWF-002 legacy advertising payload](physical-verification-evidence.md#phys-069)
- [BLE-010--BLE-016 provisioning commands](physical-verification-evidence.md#phys-070)
- [BLESEC-001--BLESEC-006, DIAG-044 BLUFI security](physical-verification-evidence.md#phys-071)
- [BWF-030--BWF-032 outgoing fragmentation and incoming reassembly](physical-verification-evidence.md#phys-073)
- [BWF-040--BWF-044 product subtypes and report payloads](physical-verification-evidence.md#phys-074)
- [BWF-003, BWF-005--BWF-007, BWF-045 deterministic GATT policy](physical-verification-evidence.md#phys-075)
- [OWN-001--OWN-008 ownership policy](physical-verification-evidence.md#phys-079)
- [LPC-001--LPC-002 periodic controller queries](physical-verification-evidence.md#phys-080)
- [STAT-001--STAT-010 motion-board snapshots and replies](physical-verification-evidence.md#phys-082)
- [UART-003--UART-008 controller link policy](physical-verification-evidence.md#phys-083)
- [HW-020 motion-board UART configuration](physical-verification-evidence.md#phys-085)
- [LPC-010--LPC-014 common controller-transfer wire layer](physical-verification-evidence.md#phys-090)
- [LPC-015--LPC-019 common transfer state behavior](physical-verification-evidence.md#phys-091)
- [LPCFW-001--LPCFW-006 controller firmware transfer](physical-verification-evidence.md#phys-092)
- [LPCCFG-001--LPCCFG-006 controller configuration transfer](physical-verification-evidence.md#phys-093)
- [UPD-004--UPD-005, UPD-020--UPD-022 aggregate loading and validation effects](physical-verification-evidence.md#phys-103)
- [UPD-060--UPD-063 update-file deletion](physical-verification-evidence.md#phys-104)
- [UPD-023, UPD-040--UPD-043 update recovery and persistence](physical-verification-evidence.md#phys-105)
- [UPD-050--UPD-052, UPD-054 visible update status](physical-verification-evidence.md#phys-106)
- [UPD-053--UPD-055 controller update handoff](physical-verification-evidence.md#phys-108)
- [RUN-010--RUN-016 serial number](physical-verification-evidence.md#phys-111)
- [RUN-020--RUN-023 wall clock](physical-verification-evidence.md#phys-112)
- [RUN-030--RUN-035 first boot and runtime counters](physical-verification-evidence.md#phys-113)
- [RUN-040--RUN-043 runtime commands](physical-verification-evidence.md#phys-114)
- [RUN-050--RUN-052 aggregated runtime status](physical-verification-evidence.md#phys-115)
- [CAM-001--CAM-002, CAM-005, CAM-008, DIAG-022 camera settings](physical-verification-evidence.md#phys-122)
- [CAM-003, CAM-009, HW-040--HW-043 camera hardware](physical-verification-evidence.md#phys-123)
- [WEB-010--WEB-013 static-file and firmware identity policy](physical-verification-evidence.md#phys-125)
- [WEB-006--WEB-009 HTTP parser and response policy](physical-verification-evidence.md#phys-126)
- [WEB-006 JSON input policy](physical-verification-evidence.md#phys-127)
- [WEBUP-001 multipart Content-Type policy](physical-verification-evidence.md#phys-129)
- [DIAG-034 controller-transfer lifecycle diagnostics](physical-verification-evidence.md#phys-134)
- [WEB-011 static-file serving](physical-verification-evidence.md#phys-144)
- [PROJ-WEBUI-001 configuration web interface](physical-verification-evidence.md#phys-148)
- [LIVE-001--LIVE-012 live WebSocket control, arbitration, streaming, and lazy capability](physical-verification-evidence.md#phys-151)
- [PREV-010 preview path policy](physical-verification-evidence.md#phys-153)
- [AVI-001--AVI-005 preview acceptance](physical-verification-evidence.md#phys-154)
- [PREV-001--PREV-007 preview JSON request policy](physical-verification-evidence.md#phys-155)
- [PREV-010--PREV-012, PREV-015 preview open admission](physical-verification-evidence.md#phys-157)
- [PREV-028--PREV-029 preview frame scheduling](physical-verification-evidence.md#phys-160)
- [PREV-001, PREV-006 preview WebSocket input boundary](physical-verification-evidence.md#phys-161)
- [WEB-003, WEB-008 WebSocket route registration](physical-verification-evidence.md#phys-162)
- [REC-001--REC-002 recording command policy](physical-verification-evidence.md#phys-166)
- [BOOT-010--BOOT-013 startup availability and retention](physical-verification-evidence.md#phys-170)
- [HW-030--HW-032, BOOT-013--BOOT-014 SD card adapter](physical-verification-evidence.md#phys-171)
- [BOOT-013, DIAG logging SD adapter](physical-verification-evidence.md#phys-172)
- [DIAG capture global hook](physical-verification-evidence.md#phys-173)
- [DIAG capture-to-log composition](physical-verification-evidence.md#phys-174)
- [DIAG-026 SD access failure cause](physical-verification-evidence.md#phys-175)
- [BOOT-001--BOOT-003 persistent-store initialization and recovery](physical-verification-evidence.md#phys-176)
- [RUN-030--RUN-035 runtime persistence backend](physical-verification-evidence.md#phys-177)
- [RUN-030--RUN-035 runtime startup composition](physical-verification-evidence.md#phys-178)
- [RUN-020--RUN-023 wall-clock target adapter](physical-verification-evidence.md#phys-180)
- [RUN-020--RUN-023 wall-clock command composition](physical-verification-evidence.md#phys-181)
- [RUN-010 serial-number target composition](physical-verification-evidence.md#phys-185)
- [TCP-012--TCP-013 connection capacity and selective acknowledgement](physical-verification-evidence.md#phys-190)
- [TCP-006--TCP-008 transmit policy](physical-verification-evidence.md#phys-191)
- [ROUTE-001--ROUTE-018 TCP dispatch composition](physical-verification-evidence.md#phys-194)
- [TCP controller forwarding](physical-verification-evidence.md#phys-195)
- [TCP dispatcher target wiring](physical-verification-evidence.md#phys-196)
- [ROUTE local-command classification](physical-verification-evidence.md#phys-198)
- [TCP origin-aware dispatch](physical-verification-evidence.md#phys-199)
- [RUN-010 TCP-local serial number](physical-verification-evidence.md#phys-201)
- [RUN-030 TCP-local runtime commands](physical-verification-evidence.md#phys-202)
- [NET-030--NET-033 TCP-local WLAN scan](physical-verification-evidence.md#phys-204)
- [NET-020--NET-026 station adapter](physical-verification-evidence.md#phys-205)
- [DISC-001--DISC-008 UDP discovery target adapter](physical-verification-evidence.md#phys-209)
- [DISC station disconnect wiring](physical-verification-evidence.md#phys-211)
- [DISC station event wiring](physical-verification-evidence.md#phys-212)
- [REC-001--REC-002 recording request state](physical-verification-evidence.md#phys-213)
- [REC-002 recording condition policy](physical-verification-evidence.md#phys-214)
- [HW-002 partition table](physical-verification-evidence.md#phys-217)
- [HW-004--HW-005 CPU, flash, PSRAM, security](physical-verification-evidence.md#phys-218)

## Ready on the current Z1

No remaining `Pending fixture` row can be closed safely by the current Z1 and
host alone. Recoverable USB/Wi-Fi/BLE/SD/camera checks have either reached
`Yes` or `Partial`; the latter name their narrower unresolved boundary in the
evidence ledger.

## Ready through mocks or deterministic testhooks

These boundaries are unsafe or unreliable to provoke naturally. They can be implemented and run without new physical equipment, but simulator evidence remains distinct from physical conformance.

- [USB streamed-play preparation](physical-verification-evidence.md#phys-011)
- [DIAG-027 transfer-owner and setup diagnostics](physical-verification-evidence.md#phys-035)
- [UPD-006 update processor initialization](physical-verification-evidence.md#phys-110)
- [DIAG-030 aggregate header diagnostics](physical-verification-evidence.md#phys-131)
- [DIAG-031 persisted update recovery diagnostics](physical-verification-evidence.md#phys-132)
- [DIAG-032 update failure diagnostics](physical-verification-evidence.md#phys-133)
- [DIAG-038 controller-output saturation and non-owner file data](physical-verification-evidence.md#phys-137)
- [DIAG-039 file-transfer capacity diagnostics](physical-verification-evidence.md#phys-138)
- [DIAG-041 live-media resource diagnostics](physical-verification-evidence.md#phys-140)
- [DIAG-042 missing aggregate diagnostics](physical-verification-evidence.md#phys-141)
- [DIAG-043 runtime accounting diagnostics](physical-verification-evidence.md#phys-142)
- [TRN-005--TRN-006 global host-output policy](physical-verification-evidence.md#phys-187)

## Needs controlled controller or machine interaction

The hardware is present, but these cases can affect controller firmware, configuration, factory data, or streamed play. Run them only with an agreed idle/service-mode setup, recovery images, and an explicit restoration check.

- [LPCFAC-001--LPCFAC-005 controller factory-data transfer](physical-verification-evidence.md#phys-094)
- [PLAY-001--PLAY-007 streamed-play preparation and status](physical-verification-evidence.md#phys-095)
- [PLAY-010--PLAY-011, PLAY-018 play controller lifecycle](physical-verification-evidence.md#phys-096)
- [PLAY-007, PLAY-014 streamed-play logical lines](physical-verification-evidence.md#phys-097)
- [PLAY-012--PLAY-017 streamed-play data exchange](physical-verification-evidence.md#phys-098)
- [PLAY-019--PLAY-020 streamed-play goto exchange](physical-verification-evidence.md#phys-099)
- [PLAY-021 streamed-play family inbox](physical-verification-evidence.md#phys-100)
- [PLAY-022--PLAY-023 streamed-play resource failures](physical-verification-evidence.md#phys-101)
- [DIAG-035--DIAG-036 controller-transfer failure and layout diagnostics](physical-verification-evidence.md#phys-135)
- [DIAG-037 streamed-play diagnostics](physical-verification-evidence.md#phys-136)
- [RUN-033--RUN-035 play-state bridge](physical-verification-evidence.md#phys-215)
- [AVI-010--AVI-013 recorded AVI writer](physical-verification-evidence.md#phys-164)
- [REC-003--REC-010 recording segment policy](physical-verification-evidence.md#phys-165)
- [REC-020--REC-024 storage retention policy](physical-verification-evidence.md#phys-167)
- [REC-021--REC-024 storage retention service](physical-verification-evidence.md#phys-168)
- [REC-021--REC-024 filesystem adapter](physical-verification-evidence.md#phys-169)
- [RUN-031 wall-clock first-boot bridge](physical-verification-evidence.md#phys-179)
- [RUN-020--RUN-023 controller command wiring](physical-verification-evidence.md#phys-182)
- [RUN-043 controller clearftm wiring](physical-verification-evidence.md#phys-183)
- [RUN-020--RUN-023 wall-clock response transport](physical-verification-evidence.md#phys-184)
- [REC-001 recording command wiring](physical-verification-evidence.md#phys-186)

## Needs external instrumentation or hardware

These cases require an active CAN peer, UART/GPIO measurement, TinyUSB endpoint control, or equivalent electrical instrumentation. The current Z1 alone cannot close them.

- [USB-008 transmit progress timeout](physical-verification-evidence.md#phys-006)
- [USB M942 CAN exercise](physical-verification-evidence.md#phys-014)
- [DIAG-021 controller receive/write diagnostics](physical-verification-evidence.md#phys-084)
- [UART-009 receive retention and candidate checks](physical-verification-evidence.md#phys-086)
- [HW-053, CAN-007--CAN-008 CAN identity and pending transmission](physical-verification-evidence.md#phys-087)
- [CAN-002--CAN-003, CAN-005--CAN-006 CANopen node identity and NMT](physical-verification-evidence.md#phys-116)
- [OD-001--OD-052 CANopen object dictionary](physical-verification-evidence.md#phys-117)
- [CAN-002 SDO configuration](physical-verification-evidence.md#phys-118)
- [CAN-010--CAN-015 M942 digital-I/O exercise](physical-verification-evidence.md#phys-119)
- [CAN-001, HW-050--HW-052 TWAI hardware](physical-verification-evidence.md#phys-120)
- [DIAG-033 CAN digital-output monitoring](physical-verification-evidence.md#phys-121)
- [HW-060--HW-061 GPIO heartbeat](physical-verification-evidence.md#phys-219)
