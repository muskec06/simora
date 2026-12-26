# Simora progress report — 2026-12-26 — phase 28 phase end

## Summary
A run now says how long the chip runs, waits and sleeps, and from data sheet currents how long a battery lasts: in the report, live in the workbench and for the assistant.
It is an estimate. Main finding of the gate: the check that breaks parts called an app that speaks every 5 s dead, because it listened for 4 s.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 28/01 time asleep | 3c439bf | running, idle, light and deep sleep from the engines (QEMU patch 0028), key `power_time` |
| 28/02 current and battery | 642b6de | 14 chips and ten part models with data sheet currents; key `battery` |
| 28/03 battery in the workbench | 495ac91 | tab "Battery", the assistant's action, two evaluation tasks, an example on 19 boards |
| 28/04 gate | 924a106 | full run 51978741337 on 4b45381; two red jobs looked into |

## Measurements
| Metric | Value | Previous (phase 27 end) |
| --- | --- | --- |
| Unit tests | 995 passed, 6 skipped | 934 |
| Scenarios and twins that behave as they must | 860 of 861 pairs | 848 of 848 |
| Part tasks | 539 of 539, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 337 yes, 23 refused / 1804 of 1804 | the same |
| Battery example, 500 mAh, estimate: sleeps / waits awake | L476RG 560 / 7 days, ESP32-C3 58 / 1.3 days | — |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- T-046: phase 29: stack and heap read from outside the unchanged firmware.

## Risks and open points
- vibration/esp32s3: failed once in the full run, cause not known; it passed in three runs on Actions afterwards, and here, also with six copies at once.
- A sleeping ESP32-C3 costs three times real time (20 s took 58 s) → 29/04.
- Parts without a current in their data sheet table here (AHT20, SCD4x, TFTs, W5500) are reported as not known.
- Nothing has been compared with hardware → 5/03.

## Next
- 29/01 stack depth is done (29b89ba); then 29/02 heap over time, 29/03 the workbench, 29/04 sleep at full speed, 29/05 gate.
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
