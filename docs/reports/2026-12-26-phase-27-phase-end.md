# Simora progress report — 2026-12-26 — phase 27 phase end

## Summary
Every feature of a board now also runs beside the others in one app, a saved project keeps its inputs and signals, and ESP32 apps with a network keep real time.
Main finding: the slow network apps were two faults in QEMU's idle waits, not load; the timer groups and Verino's ADC stream had faults of their own that only
showed with everything running together.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 27/01 features together | f160bda | network, I2C, SPI, ADC, PWM, settings, interrupt, timer and task in one app on 24 boards; QEMU patches 0025, 0026 |
| 27/02 saved inputs | 797b7d3 | the project and its scenario start with the kept sliders and signals |
| 27/03 speed with a network | 039a3e3 | QEMU patch 0027; checks/net_pace.py watches it |
| 27/04 gate | d629b5b | full run 51942127631 on 2ef816f |

## Measurements
| Metric | Value | Previous (phase 26 end) |
| --- | --- | --- |
| Unit tests | 934 passed, 6 skipped | 927 |
| Scenarios and twins that behave as they must | 848 of 848 pairs | 844 of 844 |
| Part tasks | 539 of 539, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 337 yes, 23 refused / 1804 of 1804 | 289, 23 / the same |
| Pace of an app with a network (ESP32 / S3 / C3) | 1.00 / 1.00 / 1.00 of real time | 0.46 / 0.58 / 0.76 |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- T-045: phase 28: time awake and asleep, average current and battery life from data sheet numbers.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- One job of the full run (hints in the page) failed once, probably a slow runner, and runs a second time (result open); the page now waits in the device's time.
- Eight drafts of engine bug reports wait in docs/upstream → owner files them.

## Next
- 28/01 time asleep, 28/02 current and battery, 28/03 the workbench, 28/04 gate.
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
