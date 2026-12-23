# Simora progress report — 2026-12-23 — phase 6 interim 2

## Summary
The ESP32-C6 is now a board like the ESP32-C3 for the user: engine, pin sensors, and workbench with live sessions.
37 of 39 drivers have a passing run and a failing twin on it. Main finding: the closed emulator's edges reach a part 2 to
7 us late, so parts clocked at about 1 us (HX711, 74HC165) are refused with a message instead of giving wrong readings.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 6/02 C6 engine | b2178bc | esp-emulator chosen by measurement, QEMU does not reach the app |
| 6/03a C6 engine | 582ee05 | adapter with exact time, I2C, SPI, GPIO, ADC, PWM, WS2812; 24 scenario pairs |
| 6/03b C6 pins | 767c45a | DHT, DS18B20, HC-SR04 answered inside the emulator; modem and other services on UART1 |
| 6/03c C6 workbench | 2379be3 | board, template, keypad, multiplexer, TM1637, W5500, two assistant tasks |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 530 passed, 6 skipped | 507 passed, 6 skipped |
| Scenarios and twins that behave as they must | 404 of 404 pairs (run 51282311978) | 375 of 375 pairs |
| Drivers with evidence on the ESP32-C6 | 37 of 39 | 0 |
| Evaluation tasks (reference passes, broken app fails) | 47 | 45 |
| Models twin-checked / hardware-compared | 41 of 42 / 0 | 41 of 42 / 0 |

## New decisions
- T-023: the ESP32-C6 runs on Espressif's esp-emulator, installed by the user, never shipped by Simora.

## Risks and open points
- Nothing has been compared with hardware → 5/03, needs the owner's boards.
- esp-emulator is a closed program and its binary states no licence → own process, not shipped; one adapter file to replace.
- W5500 on the C6 was run by hand only → a scenario pair when Verino's examples get a C6 env (owner's word).

## Next
- 6/04b RFID reader, 6/04c touch controller, 6/04d motor driver chip, then 6/05 nRF52840.
- Needed from the user: merge of the C6 evidence into verino-drivers' main, a push to verino for the C6 env, boards at hand.
