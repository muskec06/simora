# Simora progress report — 2027-01-01 — phase 46 interim

## Summary
Simora now judges firmware before exact times: the workbench tells a use that is too early instead of refusing it, and scenarios leave room for a later start.
Thirty I2C libraries of PlatformIO's registry run unchanged on a Black Pill and an ESP32-C3. Nearly all that stopped them were faults of Simora, not of the libraries.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 46/01 | 8ab0851 | `timing: warn` in the workbench, `strict` in scenarios and CI; 17 models tell what came too early |
| 46/02 | 84a789e | step key `after:`, `simora run --late`, about 790 waits widened |
| 46/03a | 0add5de | spikes/libraries: 30 I2C libraries without Verino, docs/libraries.md from runs with twins |
| 46/03b | 8736b79 | what 03a left to the engines: I2C time on STM32, a refused byte, addresses up to 7Fh on QEMU |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 53189753289, 8736b79) | 1133 right, none wrong in seven of eight groups, the machine of the eighth was shut down; run 53209430322 (82c6324): 1307 right, none wrong in all eight | 1281 right |
| Library rows that run as they are (two boards) | 60 of 60 | 56 of 60 after 46/03a; not measured before |
| Unit tests | 1374 passed, 6 skipped | 1360 passed, 6 skipped |
| Models twin-checked / hardware-compared | 52 / 0 | 51 / 0 |

## What the steps found
- Seven models had faults that no scenario of our own had shown: our drivers and our models came from the same reading of a datasheet. Foreign libraries are the better judge.
- Transfers without time on the STM32's I2C made a library that polls 200 times give up: here time decides whether the firmware runs.
- The widened waits of 46/02 left `checks/heap_loss.py` without its longer run; it was red in this full run and is mended. It now says so when its scenario no longer fits.

## New decisions
- T-061: the workbench starts with `timing: warn`; scenarios and CI stay strict.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- A refused byte and I2C time are not in the nRF52840, Nuvoton and i.MX RT units → on demand (T-060).

## Next
- 46/03c SPI, pin and serial libraries, 03d ESP-IDF components, 04 a CubeMX project, 05 gate.
- Needed from the user: a project of your own made with CubeMX would serve 46/04 best.
