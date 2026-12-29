# Simora progress report — 2026-12-29 — phase 34 phase end

## Summary
A firmware for Nuvoton's M031 or M032 now runs against the flash, the sleep, the serial modes, the capture, the PDMA and the USCI of its own part number. What a part lacks, or what a
firmware forgets to set up, is named in the failure. Version 0.2.0. The main finding: Nuvoton's own samples are the best test of a model, one of them showed that our flash checksum was wrong.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 34/05 capture | 0e072b8 | timers count events and measure pulses; a scenario puts a square wave on a pin of any Renode board |
| 34/06 PDMA | af6b45d | lists, bursts, time-outs, requests of UART, SPI, ADC, PWM and timers |
| 34/07a USCI | 041b052 | the third kind of serial unit as a UART or an SPI master |
| 34/07b USCI I2C | 30441f0 | the same unit as an I2C master, with time-out and a held bus |
| 34/08 gate | 1c525e0 | version 0.2.0, the full run, this report |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52481088647) | 1068, none failed | 990, none failed (phase 32) |
| Jobs of that run | 30 of 31 green; "own page" expected no battery estimate for the NuMaker, corrected in ac307f4 and green in run 52483905011 | 31 of 31 green |
| Unit tests | 1276 passed, 6 skipped | 1272 passed, 6 skipped |
| Failing twins of the Nuvoton spike | 106 | 58 |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- none (T-054, this phase before a new Nuvoton family, is done)

## Risks and open points
- Nothing has been compared with hardware → 5/03. A NuMaker-M032SE would settle the most: auto-baud at 921600, what nRTS of the USCI does without its automatic bits.
- Not there: slaves (I2C, SPI), LIN, IrDA, start from LDROM, waking by I2C address, RTC or brown-out, PDMA with I2C, two and four data lines of the QSPI (docs/limits.md).
- `services.modbus.de` exists for the M031/M032 only; on STM32 and ESP32 an RS-485 bus still has no direction.

## Next
- Phase 35: MPU-6500 and MPU-9250, `simora init` says what stopped the firmware, I2C on pins driven by hand.
- Needed from the user: where the wheel and the archives are served; a first board.
