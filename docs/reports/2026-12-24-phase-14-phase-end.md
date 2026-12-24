# Simora progress report — 2026-12-24 — phase 14 phase end

## Summary
Tasks, queues and mutexes (verino_rtos.h) work on all 23 boards, and the ESP32-C3 counts pulses. 267 of 276 pairs of board and Verino feature work;
the other 9 are refused with a reason. The full Actions run is green at the first attempt. Phase 15 (build times) is done but for its own run.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 14/02b counters-c3 | see STATUS | vr::Counter and vr::Encoder by interrupts where the chip has no counter |
| 14/03 gate | see STATUS | full run; docs/features.md written from its logs, the C3's counters and the refusals from local runs of the same check |
| 15/01, 15/02 | see STATUS | build times measured; the shown board is built ahead; no second full build for the first Wi-Fi project |

## Measurements
| Metric | Value | Previous (phase 13 end) |
| --- | --- | --- |
| Unit tests | 662 passed, 6 skipped | 658 passed |
| Scenarios and twins that behave as they must | 639 of 639 pairs (Actions run 51577687848, 97a2cd5) | 617 of 617 |
| Verino features (12) on 23 boards | 267 yes, 9 refused with a reason, 0 failed | 247 and 29 |
| Pin checks / part tasks | 1759 of 1759 / 455 of 460 | the same |
| First build of an ESP board / one changed line | 69 to 73 s / 7 to 9 s (docs/speed.md, 4 cores) | not measured |
| First Wi-Fi project on an ESP board | 7 to 9 s after the first build | another full build |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-033: phase 16 is parts that fail: unplugged, disturbed, without power.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- The 9 refusals: 6 chips without a CAN controller, the C6's emulator without TWAI, sleep on the i.MX RT (T-029, two features).
- The first ESP build stays at about 70 s: ESP-IDF's own 1100 files; the workbench hides it by building ahead.

## Next
- 15/03 gate, then 16/01 to 16/03.
- Needed from the user: a first board with one sensor; the publishing decision.
