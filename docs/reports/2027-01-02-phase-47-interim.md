# Simora progress report — 2027-01-02 — phase-47 interim

## Summary
Simora runs firmware for Microchip's SAM D21 (Arduino Zero) as it is: clocks, pins, all six SERCOMs, DMA, events, timers and PWM, ADC and DAC, flash, watchdog, sleep and supply, written from the data sheet.
Arduino's core and the BME280 and SSD1306 libraries run on it unchanged. Main finding: Arduino's `delay()` made Renode ten times slower than real time, because it asks SysTick millions of times a second.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 47/01 | e5e030a | The chip and its serial lines; an Arduino Zero's sketch blinks, reads buttons and talks |
| 47/02, 47/03 | ab8a09d | DMA, events, ADC, DAC, TC and TCC, each against the data sheet's formulas; Arduino's libraries |
| 47/04 | 1090bfe | Settings over a power cut, flash wear, watchdog, STANDBY, brown-out, currents |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1400 passed, 6 skipped | 1379 |
| Scenarios of the SAM D21 | 9 pass, their 9 twins fail where they must | none |
| Scenarios of other Renode boards run again | 20 of 20 | |
| One virtual second in `delay()` on the Zero | about 2.5 s | 10 s |
| Models twin-checked / hardware-compared | 52 / 0 | 51 / 0 |

## New decisions
- None. Microchip's device headers stay out of the repository; facts come from the data sheet.

## Risks and open points
- No byte of the model was compared with a chip → phase 5, needs a board.
- The analog comparator, the chip's USB and touch are missing → on demand (T-060); docs/limits.md says so.

## Next
- 47/05 Verino on the SAM D21, 47/06 workbench and drivers, 47/07 the gate.
- Needed from the user: nothing.
