# Simora progress report — 2026-12-24 — phase 13 phase end

## Summary
The STM32H743 (Nucleo-H743ZI) works in Verino and Simora: every spike and example with its twin, every part task, every pin of the workbench.
The full Actions run is green at the first attempt. Phase 14 (FreeRTOS on every board) is done but for its own full run.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 13/01 to 13/04 | c45757a | clock, buses, DMA, ADC, sleep, settings and CAN of the H743; workbench board `nucleo_h743zi` |
| 13/05 gate | see STATUS | full run; docs/pins.md and docs/parts.md written from its logs |
| 14/01 rtos-stm32 | 6d2534f | verino_rtos.h on every stand-alone STM32, with a load test that counts lost and late ticks |
| 14/02 rtos-rest | c74f4a4 | the same on the nRF52840 and the i.MX RT1064; a workbench example with two tasks on 23 boards |

## Measurements
| Metric | Value | Previous (phase 12 end) |
| --- | --- | --- |
| Unit tests | 658 passed, 6 skipped | 654 passed |
| Scenarios and twins that behave as they must | 617 of 617 pairs (Actions run 51569371622, ee74b1b) | 581 of 581 |
| Pin checks | 1759 of 1759 on 23 boards | 1701 of 1701 |
| Part tasks | 455 of 460 board and task pairs, 5 not offered (too few pins or a stated reason) | see docs/parts.md |
| Verino features (12) on 23 boards | 247 yes, 29 refused with a reason, 0 failed | 236 and 28 (22 boards) |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-031: Verino carries one FreeRTOS kernel for every board whose SDK has none.
- T-032: phase 15 is the wait between "Run" and the first serial output.

## Risks and open points
- Nothing has been compared with hardware → 5/03. Caches are not modelled; Verino keeps the H743's
  data cache off, firmware that turns it on is not covered (docs/limits.md).
- The 247 features are from before phase 14; the tasks and the C3's counters show in the table after the gate of phase 14.
- Builds sometimes fail with "can't create ...o" and work when repeated; cause unknown → 15/02 adds one retry.

## Next
- 14/03 gate, then 15/01 (measure) and 15/02 (cut).
- Needed from the user: a first board with one sensor; the publishing decision.
