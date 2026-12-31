# Simora progress report — 2026-12-31 — phase 38 phase end

## Summary
Phase 38 is closed: the ESP32-S3's ADC is calibrated like a chip from the factory, a driver is named once in Verino, two slow spots take less time. A full run is green in all 32 jobs at the first try.
The phase's first aim, shorter ESP-IDF builds, was measured and dropped: too little saved for the risk. This report also covers the interim one due after 38/04.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 38/01 shorter builds | 60c19de | an object cache for ESP-IDF, built, measured and dropped (T-059) |
| 38/02 a driver named once | verino ee4d935 | `devices:` is enough, `gpio: onboard`, `pio run -t pins` on every platform |
| 38/03 ADC calibration of the S3 | 132edca | eFuse calibration and the inverse of ESP-IDF's curve; `adc_cali` works at four attenuations |
| 38/04 two slow spots | 185c935 | the nRF52840's RTC and the workbench's power-cut test |
| 38/05 gate | 5366d40 | full run, version 0.6.0, phase 39's steps |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52923968949, 5366d40) | 1150, none failed | 1149, none failed |
| Jobs of that run | 32 of 32 green | 32 of 32 green |
| The eight scenario jobs together | 33593 s | 27691 s (the machines differ, 34090 s the run before) |
| Object cache: a full scenario set | 12 % less time, one pair broken by a stale linker script on the way | — |
| 1.2 s of a polling Arduino sketch on the nRF52840 (here) | 10.7 s | 19.0 s |
| Power-cut test of a Blue Pill sketch in a workbench session (here, side by side) | 85.7 s | 112.6 s |
| Unit tests (Simora / Verino) | 1308 passed, 6 skipped / 311 | 1304 passed, 6 skipped / 273 |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- T-059: scenario runs build ESP-IDF without an object cache.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- Raw ADC codes of the S3 changed: a scenario that expects raw codes needs new numbers.
- Later power cuts are watched for a shorter time: an app that works again and falls over seconds later is seen at the first cut only (docs/stress.md).

## Next
- 39/01 CPU speed follows the clock, 02 software I2C bus in the page, 03 a missing SPI part is named, 04 pin scan on Actions, 05 gate.
- Needed from the user: nothing now; where the wheel and the QEMU archives are served stays open.
