# Simora progress report — 2026-12-23 — phase 8 interim

## Summary
Simora now fails firmware that forgets the chip's setup: pins, pad multiplexers, unit clocks and analog mode on the STM32, the
i.MX RT1064 and the nRF52840. Main finding: before, most of these mistakes passed everywhere, and Verino's RT1064 backend had set up no
pads at all while every scenario was green.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 01 STM32 buses | 941dc3c | I2C and SPI need their pins and clock on six STM32 lines |
| 02 RT1064 pads | 8ca2169 | pad multiplexer, input select and clock gate; Verino now routes its pads (note 0026) |
| 03 nRF52840 | 2524284 | SCK's GPIO direction, and reports that name what is missing |
| 04 STM32 units | 7b0714a | GPIO, ADC and UART setup and every unit clock; PWM was right already |
| 04b STM32F767 | 981c60e | the same checks on the hand-written platform |

## Measurements
| Metric | Value | Previous (phase 6 end) |
| --- | --- | --- |
| Unit tests | 609 passed, 6 skipped | 599 passed, 6 skipped |
| Scenarios and twins that behave as they must | 535 of 541 pairs (Actions run 51407357955, 7b0714a), the 6 corrected and run again locally | 532 of 532 |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-025: phase 8; setup checks are on by default, `lenient: true` turns them off.

## Risks and open points
- Nothing has been compared with hardware; the checks follow reference manuals and vendor data only.
- The six pairs: a new first step moved the failing step of the twins from 2 to 3, and their comment still said 2. No engine fault.
- 04b is not in a full run yet; its four F767 pairs ran locally → the next full run.
- A snapshot could not be loaded when two Renodes compiled the same new model at once → solved for scenarios, live sessions in 06.
- The ADC check is stricter than many real chips (docs/limits.md).

## Next
- 05 ESP32 GPIO matrix and pull resistors, 06 unexplained failures and thin evidence, then the phase end.
- Needed from the user: nothing; boards for 5/03 when available.
