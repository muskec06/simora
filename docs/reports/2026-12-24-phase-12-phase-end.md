# Simora progress report — 2026-12-24 — phase 12 phase end

## Summary
The feature matrix now has twelve of Verino's features on 22 boards: 236 work, 28 are refused in words. CAN came to the G4, the i.MX RT1064 and
the ESP32 modules, sleep to the F767. The full run on Actions is green after one page check, which had given a busy runner too little time, ran again.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 12/04 gate | see STATUS | docs/features.md with 12 features; the network, CAN and Modbus examples run on every board that lists them, each with a twin |
| Phase 13 started | see STATUS | STM32H743 (Nucleo-H743ZI) in Verino and Simora; its own gate and report follow |

## Measurements
| Metric | Value | Previous (phase 11 end) |
| --- | --- | --- |
| Unit tests | 654 passed, 6 skipped | 654 passed |
| Scenarios and twins that behave as they must | 581 of 581 pairs (Actions run 51557401144, 6472b06) | 571 of 571 |
| Pin checks | 1701 of 1701 | 1701 of 1701 |
| Verino features on 22 boards | 236 yes, 28 refused with a reason, 0 failed (12 features) | 188 and 10 (9 features) |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-030: the next chip is the STM32H743.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- Two servers that build at the same time could break each other's build when one removed an old kept firmware; found by a long local run, fixed
  with a test in phase 13's commit.
- The full Actions run takes hours of runner time while the repository is public; when it is private again, minutes cost money.

## Next
- 13/05: gate of phase 13 with a full run that includes the Nucleo-H743ZI.
- Needed from the user: a first board (ESP32, ESP32-C3 or BlackPill F411) with one sensor; the publishing decision.
