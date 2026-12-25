# Simora progress report — 2026-12-25 — phase 21 phase end

## Summary
Finer measurements (RTD and 24-bit ADC over SPI), a flash and a battery gauge with their drivers, and the ESP32-C5 as the third chip on esp-emulator. The full
run had one failure in 725 pairs: an ultrasonic sensor on the ESP32-S3, which passed 196 times of 196 here, 160 of them on an overloaded machine. Its cause is
not known; the check now prints what a failed step saw, so the next one will say more.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 21/01 precision inputs | c454ef5 | MAX31865 and ADS1220: models with strict timing, drivers, twins on 13 boards |
| 21/02 flash and battery | c454ef5 | W25Q driver with the data sheet's busy times, MAX17048, a data logger that uses all four |
| 21/03 ESP32-C5 | 8be9758 | workbench board and spikes; CAN on the ESP32-C5 and C6 |
| 21/04 gate | see STATUS | full run 51728187359 |

## Measurements
| Metric | Value | Previous (phase 20 end) |
| --- | --- | --- |
| Scenarios and twins that behave as they must | 724 of 725 pairs (1308c01) | 696 of 696 |
| Part tasks | 518 of 518, 7 not offered | 495 of 495, 5 not offered |
| Verino features on 24 boards / pin checks | 279 yes, 9 refused / 1804 of 1804 | 267 yes, 9 refused / 1759 of 1759 |
| `simora stress`, five kinds of app / workbench examples | 20 of 20 / 16 of 16 | the same |
| Drivers with their part failing | 35 on 6 boards | 31 on 5 |
| Models hardware-compared | 0 | 0 |

## New decisions
- T-039: phase 22 is about radio and the SPI clock mode; the ESP32 family's own Wi-Fi and Bluetooth LE run on esp-emulator.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- gpio-sonar on the ESP32-S3 failed once in CI, cause unknown → watch the next full runs.
- Light sleep of the ESP32-C5 restarts the chip in its emulator: the workbench refuses it.

## Next
- Phase 22: 01 Wi-Fi and BLE of the C5 and C6, 02 the same for the ESP32, S3 and C3, 03 SPI clock mode, 04 LoRa (SX1262), 05 gate.
- Needed from the user: a first board with one sensor; the publishing decision.
