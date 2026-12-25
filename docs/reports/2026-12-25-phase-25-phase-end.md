# Simora progress report — 2026-12-25 — phase 25 phase end

## Summary
A whole private firmware for the ESP32-S3 runs unchanged with its real drivers and signals; everything it needed is in Simora now, and the workbench got signals and a
flash life for apps that save rarely (phase 26 has begun). Main finding: the full run caught a fault of our own. Since 25/04 QEMU had refused every DHT sensor, because
that step had run only the scenarios with ADC pins. Fixed, with a test that holds the engine's commands against its patches.

## Finished steps (since the interim report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 25/06 gate | 7b13433 | full run 51841487904 on b0cb71b; the DHT's frame repaired |
| 26/01 signals in the workbench | 9e44e1a | tones, noise and recordings on sensors and ADC pins, from the browser and the assistant |
| 26/02 flash life from bytes | 3f463b8 | the bytes written tell the life when no sector is erased three times; the ESP32-C6 too |

## Measurements
| Metric | Value | Previous (phase 24 end) |
| --- | --- | --- |
| Unit tests | 913 passed, 6 skipped | 891 (interim report) |
| Scenarios and twins that behave as they must | 836 of 840 pairs (b0cb71b); the 4 were the DHT on QEMU, fixed since (ESP32 and C3 seen right in the session, all four run again in 51850054338) | 815 of 824 |
| Part tasks | 539 of 539, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 289 yes, 23 refused / 1804 of 1804 | the same |
| `simora stress`, kinds of app | 20 of 20 | the same |
| Flash life from bytes / from counted erases | 0.987 to 1.00 on nine boards | not known without three erases |
| Models twin-checked / hardware-compared | 49 / 0 | 48 / 0 |

## New decisions
- T-043: phase 26 brings what phases 24 and 25 gave to scenarios into the workbench.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- main had the DHT fault for about an hour: a step that changes engines/qemu.py now runs the scenarios of all its commands (docs/lessons.md).
- The private firmware's behaviour over days was not run.

## Next
- 26/03 interrupted updates in the workbench, 26/04 tasks the assistant has not seen, 26/05 gate.
- Needed from the user: a first board with the vibration sensor; whether the Verino repositories stay public; merged branches deleted.
