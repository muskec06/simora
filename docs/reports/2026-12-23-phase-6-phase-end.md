# Simora progress report — 2026-12-23 — phase 6 phase end

## Summary
Simora now also runs the ESP32-C6, nRF52840, STM32G4 and STM32C0. 41 of 42 drivers have simulator evidence on the ESP32, its C3,
the STM32F4, F1, G0, G4 and C0, and the nRF52840 (ws2812: ESP32 only). Main finding: added chips exposed errors that one-chip
tests had missed, in engine models, in Verino's pin solver and in the checks.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 01 driver matrix | 2d697a4 | which driver ran on which family, with a reason for each gap |
| 02, 03a–c ESP32-C6 | b2178bc … 2379be3 | Espressif's emulator as an engine, pins, workbench |
| 04a–d drivers | 79f0af3 … dfe4b60 | EEPROM, RFID, touch panel, motor driver |
| 05a–f nRF52840 | f88a96f … 8761eaf | bus, ADC, PWM and flash models, Verino backend, workbench, drivers |
| 06a–c STM32G4, C0, RT1064 | 968cc07 … 65e01ca | two STM32 lines from rules; the RT1064 EVK on the workbench |
| 07 drivers on G4 and C0 | a07c81f | 24 new scenario pairs per board, 10 checklists |

## Measurements
| Metric | Value | Previous (phase 4 end) |
| --- | --- | --- |
| Unit tests | 599 passed, 6 skipped | 471 passed, 6 skipped |
| Scenarios and twins that behave as they must | 532 of 532 pairs (Actions run 51358439484, de9772a) | 327 of 327 |
| Board checklists in simulation | 13, and 9 twins that fail | 13, and 9 |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 39 / 0 |
| Workbench boards / evaluation tasks | 22 / 51 | not recorded |

## New decisions
- T-022 phase order, T-023 ESP32-C6 on esp-emulator, T-024 DMA units on the nRF52840.

## Risks and open points
- Nothing has been compared with hardware → 5/03; every number above is simulation only.
- net_time on the ESP32-C3 failed once (run 51334068469) and passed in the full run since; cause not found.
- Driver evidence is thin on the F7 (4 drivers) and lacks 4 drivers on the L4 and 2 on the C6; the matrix does not count the RT1064.
- One Actions runner was lost in run 51344183992 without a result; the same part passed in the next run.
- Verino's RT1064 backend does not write the pad multiplexer: no use on a real EVK yet → Verino plan C-65.

## Next
- 5/03 first boards. Phase 7 (product) stays deferred (T-014), so no other step is planned.
- Needed from the user: which boards and sensors are at hand; or a new direction for phase 7 or further chips.
