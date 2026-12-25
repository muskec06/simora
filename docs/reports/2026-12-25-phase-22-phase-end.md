# Simora progress report — 2026-12-25 — phase 22 phase end

## Summary
The ESP32 family's own Wi-Fi and Bluetooth LE run in the product's build, SPI parts insist on their clock mode, and LoRa has a model, a driver and the other end of
the link. The full run is green at the first attempt. The failure of phase 21 is explained: a tick interrupt fell on the end of the ultrasonic echo.
Phase 23 has begun: parts that are clocked faster than their data sheet now fail, which found three such drivers in Verino.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 22/01, 02 real radio | acac50c | Wi-Fi and BLE on esp-emulator for five ESP32 chips; the same firmware on two engines |
| 22/03 SPI clock mode | acac50c | a part answers only in the modes of its data sheet |
| 22/04 LoRa | f6cb033 | SX1262 on 15 boards, workbench part; model lines change at their exact time |
| 22/05 gate | 5e68e87 | full run 51751350777 |
| 23/01 to 03 speed | eea9458 | CPU speed of the chip; SPI and I2C clock rates |
| 23/04 set-up by phone | 3710afd | partial: scenarios on three chips, not yet in the workbench |

## Measurements
| Metric | Value | Previous (phase 21 end) |
| --- | --- | --- |
| Scenarios and twins that behave as they must | 775 of 775 pairs (5e68e87) | 724 of 725 |
| Part tasks | 518 of 518, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 279 yes, 9 refused / 1804 of 1804 | the same |
| `simora stress`, five kinds of app / workbench examples | 20 of 20 / 16 of 16 | the same |
| Same firmware on QEMU and esp-emulator | 67 the same, 0 different, 19 not possible there | not measured |
| Instructions per virtual second, ESP32 / C6 / STM32F411 | 29 / 160 / 100 million | not measured |
| Models hardware-compared | 0 | 0 |

## New decisions
- T-040: no board computes faster than its chip, and a part clocked above its data sheet fails on SPI and I2C.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- The ESP32, S3 and C3 on QEMU compute up to 8 times slower than the chip: polled times of some 10 us are not exact (docs/limits.md).
- The phase 23 changes ran here on the scenarios they touch; the full run on them is started, its result is open.

## Next
- 23/04 rest: Bluetooth and Wi-Fi in one workbench app, an evaluation task; `lora-sensor` in checks/task_matrix.py. Then 23/05 gate.
- Needed from the user: a first board with one sensor; whether the Verino repositories stay public; the merged branches on GitHub deleted.
