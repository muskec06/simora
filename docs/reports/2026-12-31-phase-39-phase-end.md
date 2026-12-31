# Simora progress report — 2026-12-31 — phase 39 phase end

## Summary
Phase 39 is closed: STM32 and Nuvoton boards compute at the clock their firmware sets, own projects get more help with parts that are missing, and a deadline in a scenario means what it reads.
A full run is green in all 33 jobs at the first try. Details of 39/01 to 39/04: the interim report of the same day.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 39/01 to 39/04 | f51009e to dd5a435 | speed follows the clock, software I2C in the page, missing SPI part, pin scan |
| 39/05 exact windows | 3a5831a | `within` ends to the microsecond and begins at the pin change before it |
| 39/06 gate | 3a5831a | full run, version 0.7.0, phase 40's steps |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 53000933341, 3a5831a) | 1161, none failed | 1150, none failed |
| Jobs of that run | 33 of 33 green | 32 of 32 green |
| Twins that miss a deadline by 20 ms and fail (QEMU, esp-emulator, Renode) | 6 of 6 | 2 of 6 |
| Existing steps met behind their window (757 reports here) | 15 of about 2800, none a real miss | not measured |
| Unit tests (Simora / Verino) | 1318 passed, 6 skipped / 311 | 1308 passed, 6 skipped / 311 |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- None.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- A line of the console has no time of its own: a window behind it still begins up to 100 ms late → 40/02.
- An app that restarts at once is slow on Renode, 50 ms of computer time for each start → 40/01.
- About 230 Verino scenarios fix the timer clocks and so hide a wrong PLL → 40/03.

## Next
- 40/01 cheaper restarts, 02 times of console lines, 03 no fixed clocks in Verino's STM32 scenarios, 04 missing SPI parts on the C5 and C6, 05 gate.
- Needed from the user: nothing now; where the wheel and the QEMU archives are served stays open.
