# Simora progress report — 2026-12-30 — phase 37 phase end

## Summary
Phase 37 is closed: drivers name their needs, the pin solver uses them, and a full run of everything is green in all 32 jobs at the first try.
A full run spends its time compiling ESP-IDF; a way to halve such a build is measured and is the first step of phase 38.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 37/05 gate | dcf9837 | full run, version 0.5.0, phase 38's steps (37/01 to 04: interim report of the same day) |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52826266852, 2ebe861) | 1149, none failed | 1149, none failed |
| Jobs of that run | 32 of 32 green | 31 of 32, green after a mend |
| The eight scenario jobs together | 27691 s | 34090 s (same code; the machines differ) |
| ESP-IDF build of another example, one folder and a cache (esp32c3, here) | 35 s | 75 s |
| Unit tests (Simora / Verino) | 1304 passed, 6 skipped / 273 | same |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- T-058 (interim report): no scenario pair is skipped by the hash of its firmware.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- The build time on Actions swings by a fifth between two runs of the same code, so 38/01 has to compare builds, not only whole jobs.

## Next
- 38/01 shorter ESP-IDF builds, 02 a driver named once, 03 ADC calibration of the S3, 04 two slow spots, 05 gate.
- Needed from the user: nothing now; where the wheel and the QEMU archives are served stays open.
