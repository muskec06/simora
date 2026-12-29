# Simora progress report — 2026-12-29 — phase 34 interim

## Summary
Half of phase 34 is done: each M031 and M032 has the units and pins of its own data sheet, writes its flash, sleeps and wakes, and talks RS-485. A firmware that does one of these wrong
fails with the cause in one sentence, for example "DE went low before the last byte was out". The main finding: three of our own example programs had such a mistake, and the model found it.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 34/01 parts | d2c8ffd | 38 part numbers with their own units, pins and memory; a missing unit is named |
| 34/02 flash, CRC, divider | 6911024 | erase and program with their times and guards; flash wear counted |
| 34/03 sleep | e9be021 | power-down, wake flags, `power_time` and battery life |
| 34/04 UART modes | 5669e89 | RS-485 with the direction pin, flow control, auto-baud, one wire; a Modbus meter answers |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1272 passed, 6 skipped | 1262 passed, 6 skipped |
| Pairs of the Nuvoton spike | 58 | 30 |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |
| Last full run on Actions | phase 32 (990 pairs, none failed); since then only what the steps touch | same |

## New decisions
- none

## Risks and open points
- The manual is silent in places: auto-baud gives 57485 for 57600 because the divider adds 2, which only a chip can confirm. Nothing has been compared with hardware → 5/03.
- The direction pin of an RS-485 transceiver (`services.modbus.de`) exists for the M031/M032 only; on STM32 and ESP32 the bus still has no direction.
- USCI (34/07) is the largest unit left and only one of the parts in stock has it; it stays last and may be split.

## Next
- 34/05 timer and PWM capture, 34/06 PDMA, 34/07 USCI, 34/08 gate with the full run and version 0.2.0.
- Needed from the user: where the wheel and the archives are served; a first board.
