# Simora progress report — 2026-12-27 — phase 29 phase end

## Summary
A run says how deep each stack went and what the heap loses in an hour, read from outside the unchanged firmware; a sleeping ESP32 costs no computer time.
The full run is green in every job (one pair had failed in phase 28), with 15 more scenario pairs than the last one.

## Finished steps (since the interim report of the same day)
| Step | Commit | One sentence |
| --- | --- | --- |
| 29/05 gate | this commit | full run 52085078218 on 548e1d0; the log now shows what the stack and heap checks measured |

Steps 29/01 to 29/04: docs/reports/2026-12-27-phase-29-interim.md.

## Measurements
| Metric | Value | Previous (phase 28 end) |
| --- | --- | --- |
| Unit tests | 1008 passed, 6 skipped | 995 |
| Scenarios and twins that behave as they must | 876 of 876 pairs | 860 of 861 |
| Part tasks | 539 of 539, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 337 yes, 23 refused / 1804 of 1804 | the same |
| battery_logger on Actions, device seconds a second: ESP32 / S3 / C3 | 24.3 / 17.7 / 23.0 | — (here, before patch 0029: 0.57 / not measured alone / 0.31) |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- T-047: phase 30: which functions and lines of the unchanged firmware no scenario has run, on request.

## Risks and open points
- vibration/esp32s3 passed this time; why it failed once in the full run of phase 28 is still not known.
- An ESP32 takes about 1.8 s of computer time here for each start after a deep sleep.
- Watching the code that runs makes Renode 1.75 times slower (tried) → only on request; for live sessions to be measured in 30/03.
- Nothing has been compared with hardware → 5/03.

## Next
- 30/01 functions that never ran, 30/02 lines and a file for other tools, 30/03 the workbench, 30/04 gate.
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
