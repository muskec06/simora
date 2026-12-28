# Simora progress report — 2026-12-28 — phase 31 phase end

## Summary
Simora now runs projects that know nothing of it: a PlatformIO, ESP-IDF or CubeMX folder, or an ELF file, starts with `simora init` or on the live page. Agents that saw only the
one-page guide and a stranger's project had a green scenario and a red twin in about two to three minutes. The full Actions run is green in all 29 jobs.

## Finished steps (since the last interim report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 31/05 first user | 7153870 | docs/start.md, tried on three projects of others: 3 of 3; a fourth showed that SPI by hand was missing |
| 31/05b buses by hand | 899e029 | SPI on ordinary pins, on QEMU and Renode: Adafruit's MAX31855 example runs as it comes |
| 31/06 gate | 159878c | full run, this report |
| 33/01a, 01b, 02, 03 | b19d736 6909784 98db6d8 28d7365 | meanwhile: Nuvoton M031/M032 from the chip to I2C and SPI; `pio run -t simulate`, a PlatformIO platform |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52279569100) | 960, none failed | not counted |
| Unit tests | 1251 passed, 6 skipped | 1141 passed, 6 skipped |
| Projects started without an edit, with twins | 43 of 43 (11 ESP32 family, 32 STM32) | 11 |
| Own projects on the page, with twins | 6 of 6 | 6 of 6 |
| Pins of the boards (in, out, ADC, PWM) | 1804 of 1804 | not counted |
| Example pairs of the page; under stress | 298, 0 failed; 18, 0 failed | not counted |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- T-049; T-050 and T-051: Nuvoton's NuMicro and PlatformIO go before the installation phase (owner's wish).

## Risks and open points
- "First user" was an agent, not a person; CubeMX was tried with a hand-written .ioc only.
- No software I2C; SPI by hand not on the ESP32-C5 and C6; no Arm chip has its ADC errors or noise.
- Nothing has been compared with hardware → 5/03.

## Next
- 33/04: full run with the ADC, the PWM and the NuMaker board, then the report of phase 33. After it the owner picks: phase 32 (installation in one command) or more Nuvoton (M480).
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
