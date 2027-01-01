# Simora progress report — 2027-01-01 — phase 40 phase end

## Summary
Phase 40 is closed: a line on the console has a time of its own, so a deadline behind it holds exactly; the STM32 boards follow the clock that their firmware sets, in the workbench and in Verino;
a board that starts again and again no longer costs minutes; the C5 and C6 name a missing SPI part as the other chips do.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 40/01 cheaper restarts | cd6d8b8 | a start takes 40 ms instead of 50 (BlackPill); a step ends after 200 restarts |
| 40/02 times of lines | 81bb4ac, c7fe313 | each line has its time on the three engines, the next window begins there |
| 40/03 no fixed clocks | ac54a1e, verino 9f66e82 | 209 Verino scenarios and 10 boards of the workbench without them |
| 40/04 C5 and C6 buses | fc0eacb, 1ba8141 | a missing SPI part beside another one, and a select that the unit drives itself |
| 40/05 gate | aa3d087 | full run, version 0.8.0, phase 41's steps |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 53046504749, fc0eacb) | 1168, none failed | 1161, none failed |
| Jobs of that run | 32 of 33 green; "missing" lacked four builds, green in run 53060458730 | 33 of 33 green |
| A scenario of 30 s that fails because the board restarts all the time | 15 s | about 40 min |
| Time of a console line, late by at most | 0 (Renode, QEMU), 1 ms (C5, C6) | 100 ms |
| Cost of it at 1000 lines a second | 5 % (Renode), none (QEMU), 0.08 s per virtual second (C6) | - |
| Unit tests (Simora / Verino) | 1324 passed, 6 skipped / 311 | 1318 passed, 6 skipped / 311 |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## What the steps found
- The first full run with exact lines failed 11 pairs: 8 by a fault in the runner, mended; 3 scenarios had windows that only the old slack made long enough.
- Four failing twins for Modbus in Verino had run with the clock of another board.
- The aim of a third less for a restart was not reached: the rest is the firmware's own waiting.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- F767 and H743 still have fixed clocks in the workbench and in 20 Verino scenarios → 41/01; about 700 scenario files of Simora too → 41/02.

## Next
- 41/01 clocks of the F767 and H743, 02 Simora's scenarios without fixed clocks, 03 a held software I2C bus, 04 the M031 wakes by RTC and brown-out, 05 gate.
- Needed from the user: nothing now; where the wheel and the QEMU archives are served stays open.
