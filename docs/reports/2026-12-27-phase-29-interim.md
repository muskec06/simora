# Simora progress report — 2026-12-27 — phase 29 interim

## Summary
A run now says how deep each stack went and what the heap loses in an hour, read from outside the unchanged firmware, in the report, live in the workbench and for the
assistant. A sleeping ESP32 no longer costs computer time. What is left of the phase is its gate: the full run.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 29/01 stack depth | 29b89ba | least stack left of each task, `main` and the interrupts; key `stacks` |
| 29/02 memory over time | 1632555 | heap in use, its peak and the loss per hour; key `heap` |
| 29/03 memory in the workbench | 0990593 | live line and notes, stack kinds in the stress check, an evaluation task |
| 29/04 sleep at full speed | 0b98f16 | QEMU patch 0029: the CPUs stand still while the chip sleeps |

## Measurements
| Metric | Value | Previous (phase 28 end) |
| --- | --- | --- |
| Unit tests | 1008 passed, 6 skipped | 995 |
| Scenarios and twins that behave as they must | no full run since; 49 of 49 pairs for 29/04 | 860 of 861 pairs |
| battery_logger, device seconds a second: ESP32 / ESP32-C3 | 14.5 / 12.2 | 0.57 / 0.31 |
| The same app waiting instead of sleeping (ESP32 / S3 / C3) | 5.3 / 4.7 / 7.7 | — |
| `power_time`, new engine against the old, 8 s | within 1.3 ms on three chips | — |
| Heap loss found against the loss built in | within 1.2 to 3.1 % on six boards | — |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- None since T-046.

## Risks and open points
- checks/stack_depth.py, heap_loss.py and sleep_pace.py have never run on Actions → 29/05 is their first time.
- An ESP32 takes about 1.8 s of computer time for each start after a deep sleep; an app that wakes often is slow.
- vibration/esp32s3 failed once in the last full run, cause not known → watch it in 29/05.
- Nothing has been compared with hardware → 5/03.

## Next
- 29/05: full Actions run, generated documents, phase report, the next phase's step files.
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
