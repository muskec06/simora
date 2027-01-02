# Simora progress report — 2027-01-02 — phase 46 interim 2

## Summary
Well-known libraries on SPI, single pins, serial lines and the network run unchanged, and now also components of Espressif's registry in ESP-IDF programs, LVGL and MQTT among them.
Again nearly all that stopped them were faults of Simora; they are mended in the engines and models.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 46/03c | e9fe469 | 19 more Arduino libraries on SPI and pins; the C3's clock, Search ROM, the ILI9341's mirrored glass |
| 46/03d | d03cc72 | GPS, Modbus, MQTT, JSON and the W5500 on the serial lines and the network |
| 46/03e | b68d8e7 | an input that nobody drives follows its pull resistor, on QEMU and Renode |
| 46/03f | ed0470f | ESP-IDF components on an ESP32-C3; RMT receive, SPI phases of odd bits, a chip select that stays |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 53229441334, c5a6311, before 03f) | 1323 right, none wrong | 1307 right |
| Scenarios run locally with 03f's engine | 333 of QEMU and 23 of Renode, all right | 315 and 130 after 03e |
| Arduino library rows that run as they are (two boards) | 110 of 120; 10 are the libraries' own limits | 60 of 60 |
| ESP-IDF component rows (ESP32-C3) | 36 of 37; espressif/mpu6050 does not build with ESP-IDF 6.1 | not measured before |
| Unit tests | 1381 passed, 6 skipped | 1374 passed, 6 skipped |
| Models twin-checked / hardware-compared | 52 / 0 | 52 / 0 |

## What the steps found
- A button with its pull-up looked pressed until a scenario drove the pin: our own drivers had always been tested with driven pins.
- ESP-IDF components use the chip's units harder than our drivers do: 1-Wire over RMT, command and address phases that share a byte, one chip select over several transactions.
- Two right-looking data sheets differ: after a software reset the ILI9341 wants its long wait only when awake, the ST7789 says so of a sleeping panel. The model had one rule for both.

## New decisions
- None.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- Carrier, glitch filter and DMA of the RMT are not modelled → on demand (T-060).

## Next
- 46/04 a CubeMX project, 46/05 gate (0.14.0).
- Needed from the user: a project of your own made with CubeMX would serve 46/04 best.
