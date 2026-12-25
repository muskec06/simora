# Simora progress report — 2026-12-25 — phase 20 phase end

## Summary
The failures of phases 16 to 19 now run on the ESP32 family too, where Verino stands on ESP-IDF's drivers: a part that fails, the millisecond clock turning
over, RAM that holds anything after power-up. They found one bug in Verino (only eight I2C addresses fitted on a bus of the ESP32 family), fixed.
The full run was green at the first attempt.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 20/01 every driver with its part failing | 753276a | the drivers behave on the ESP32, S3, C3 and C6 as on the BlackPill |
| 20/02 the clock turn | 753276a | `clock:` and `SIMORA_CLOCK` on the ESP32, S3 and C3 (QEMU patch 0015) |
| 20/03 random RAM | 753276a | the same three chips (QEMU patch 0016) |
| 20/04 gate | see STATUS | full run 51716412569 |

## Measurements
| Metric | Value | Previous (phase 19 end) |
| --- | --- | --- |
| Scenarios and twins that behave as they must | 696 of 696 pairs, first attempt (264a4f8) | 682 of 682 |
| Part tasks | 495 of 495, 5 not offered | the same |
| Verino features on 23 boards / pin checks | 267 yes, 9 refused / 1759 of 1759 | the same |
| `simora stress`, five kinds of app / workbench examples | 20 of 20 / 16 of 16 | the same |
| Pairs run across the turn of the clock on the ESP32, S3 and C3 | 98 of 106; the 8 are explained in the handoff note of 20/02 | 0 |
| Models hardware-compared | 0 | 0 |

## New decisions
- T-038: phase 21 adds finer inputs, storage, a battery gauge and the ESP32-C5.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- The ESP32-C6 has neither the clock turn nor random RAM: its emulator is a closed program (docs/limits.md).
- No engine compares the SPI clock mode a driver chose with what the part takes (docs/limits.md) → a later phase.

## Next
- 21/03 the ESP32-C5 and the gate of phase 21.
- Needed from the user: a first board with one sensor; the publishing decision.
