# Physical verification skips

This ledger accounts for normative firmware requirements whose automated
verification is complete, but whose remaining physical boundary requires
external devices, electrical instrumentation, deterministic fault injection,
or disposable/recoverable machine state outside the firmware acceptance
fixture.

`Skipped` is not a pass and does not claim electrical or machine-level
conformance. It means that the requirement remains covered by specification-
derived automated tests and target integration evidence, while the additional
physical experiment is deliberately outside this firmware project's acceptance
scope. A row may return to the active backlog if the required fixture becomes
part of that scope.

Tests or experiments without a normative requirement do not belong in this
ledger. They are either removed from the acceptance suite or explicitly marked
as non-conformance investigations.

## External device or electrical instrumentation

- [USB-008 transmit progress timeout](physical-verification-evidence.md#phys-006)
- [ROUTE-012--ROUTE-013 USB streamed-play composition](physical-verification-evidence.md#phys-011)
- [ROUTE-015, CAN-010--CAN-015 USB M942 composition](physical-verification-evidence.md#phys-014)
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

## Deterministic resource or fault injection

- [DIAG-027 transfer-owner and setup diagnostics](physical-verification-evidence.md#phys-035)
- [PLAY-022--PLAY-023 streamed-play resource failures](physical-verification-evidence.md#phys-101)
- [UPD-006 update processor initialization](physical-verification-evidence.md#phys-110)
- [DIAG-032 update failure diagnostics](physical-verification-evidence.md#phys-133)
- [DIAG-035--DIAG-036 controller-transfer failure and layout diagnostics](physical-verification-evidence.md#phys-135)
- [DIAG-037 streamed-play diagnostics](physical-verification-evidence.md#phys-136)
- [DIAG-038 controller-output saturation and non-owner file data](physical-verification-evidence.md#phys-137)
- [DIAG-039 file-transfer capacity diagnostics](physical-verification-evidence.md#phys-138)
- [DIAG-041 live-media resource diagnostics](physical-verification-evidence.md#phys-140)
- [DIAG-043 runtime accounting diagnostics](physical-verification-evidence.md#phys-142)
- [TRN-005--TRN-006 global host-output policy](physical-verification-evidence.md#phys-187)

## Special recovery or programmable controller fixture

- [LPCFAC-001--LPCFAC-005 controller factory-data transfer](physical-verification-evidence.md#phys-094)
- [RUN-020--RUN-023 controller command wiring](physical-verification-evidence.md#phys-182)
- [RUN-043 controller clearftm wiring](physical-verification-evidence.md#phys-183)
- [RUN-020--RUN-023 wall-clock response transport](physical-verification-evidence.md#phys-184)
- [REC-001 recording command wiring](physical-verification-evidence.md#phys-186)
