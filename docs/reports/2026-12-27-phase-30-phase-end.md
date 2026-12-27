# Simora progress report — 2026-12-27 — phase 30 phase end

## Summary
A run says which functions and lines of the unchanged firmware no input has reached, in the report and beside the editor's lines. The first full run
failed in 4 pairs; each had a cause, none was chance. The second full run is green in every job.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 30/01 code that never ran | 7228cbf | functions without a run, on request, on QEMU and Renode |
| 30/02 lines | 719f5be | lines and an lcov file; honest about what the optimiser hides |
| 30/03 in the workbench | 37e93e0 | marks beside the lines while the board runs, for the assistant too |
| 30/04 gate | this commit | full run 52151955810 on 12e8316 |
| 31/01a firmware without Verino | e3896c6 | ESP-IDF and Arduino with default settings start on the ESP32, S3 and C3 |
| 31/01b the clock the firmware set | c57e22d | an STM32 runs at the clock its firmware writes, on eight families |

## Measurements
| Metric | Value | Previous (phase 29 end) |
| --- | --- | --- |
| Unit tests | 1071 passed, 6 skipped | 1008 |
| Scenarios and twins that behave as they must | 916 of 916 pairs | 876 of 876 |
| Part tasks | 539 of 539, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 337 yes, 23 refused / 1804 of 1804 | the same |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## What the first full run (52138673773) found
- timer/esp32s3, sleep/esp32c6: apps start 60 ms earlier since they no longer carry the ADC driver; the scenarios were too narrow.
- heap/esp32c3: the heap check missed a real loss when one low sample came late. net-esp32 server: closed connections counted as a loss on a slow computer.

## New decisions
- T-048: phase 31, a project of the user's own, without Verino.

## Risks and open points
- Until 31/01b an STM32 firmware with a clock of its own ran at the wrong speed without a word; seven of our own scenarios had a wrong clock written down too.
- Nothing has been compared with hardware → 5/03.

## Next
- 31/01c on Actions, then 31/02 vendor drivers, 31/03 start from a folder.
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
