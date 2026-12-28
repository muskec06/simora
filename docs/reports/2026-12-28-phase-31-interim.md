# Simora progress report — 2026-12-28 — phase 31 interim

## Summary
A project that knows nothing of Simora or Verino runs: ST's HAL, ESP-IDF's drivers and Arduino with libraries as they come, on 14 boards. Each of the
three ways found faults that Verino's own drivers never touched; that is the main finding, since these are the projects a customer brings.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 31/01c other tools and chips | 6bfd407 | ESP-IDF on the C5 and C6, Arduino on the nRF52840, Zephyr on four chips |
| 31/02a STM32 HAL | cb70090 | five buses polled, by interrupt and by DMA on eight STM32 boards |
| 31/02b ESP-IDF drivers | 3ea9154 | the same on the ESP32, S3, C3, C5 and C6 |
| 31/02c Arduino and libraries | a02e90c | one sketch on 14 boards; Adafruit's BME280 and SSD1306 libraries read and draw the right values |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1079 passed, 6 skipped | 1071 |
| Scenarios and twins that behave as they must | 938 of 938 pairs (run 52185366708); 14 more since 02c | 916 of 916 pairs |
| Buses through vendors' drivers (docs/drivers.md) | three tables, 27 board columns, no gap without a name | none |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## What the vendors' code found (all mended)
- STM32: no cycle counter, so Arduino's `delayMicroseconds()` hung; a one-byte I2C read by interrupt ran over the stack; DMA requests of I2C and timers;
  a refused I2C address took no time.
- ESP32: the high-speed LEDC group was missing (`analogWrite` hung); fades had no end; the SPI interrupt never came.
- Parts: the BME280 forgot the scenario's temperature at a soft reset, with which Adafruit's library begins.

## New decisions
- None (T-048 stands).

## Risks and open points
- Refused by name: Adafruit GFX on the STM32H7 does not compile; Arduino on the nRF52840 has one UART, and its SPI and PWM need `pinMode` lines that the data sheet asks for.
- The ESP32-S3's eFuse holds no ADC calibration here; millivolts there are raw codes.
- Nothing has been compared with hardware → 5/03.

## Next
- 31/03 start from a folder (`simora init`), 31/04 own project in the workbench, 31/05 first user, 31/06 gate.
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
