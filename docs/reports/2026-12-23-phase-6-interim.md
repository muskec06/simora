# Simora progress report — 2026-12-23 — phase 6 interim

## Summary
The parity kit for the first board run is ready but no board has been involved. Every driver now runs on Xtensa, RISC-V
and three STM32 families or has a written reason, and the first new driver of phase 6 (I2C memory) exists. Main
finding: scenarios on more boards keep finding engine faults, five in this period, that one board per driver had hidden.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 5/01 workbench rest | 7095c01 | the rest of the page review, each point held by a check |
| 5/02 parity kit | 96ef452 | one firmware for a board and Simora, compared log by log; dry run only |
| 6/01 driver matrix | 2d697a4 | 38 drivers on five kinds of chip; ws2812 has no STM32 backend |
| 6/04a I2C memory | 79f0af3 | 24LC256 and MB85RC256V; a device can refuse its address on every engine |

6/02 (ESP32-C6 engine) is measured: esp-emulator runs Simora's models on the C6, QEMU does not reach the app.

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 507 passed, 6 skipped | 471 passed, 6 skipped |
| Scenarios and twins that behave as they must | full run 51251005034 at 79f0af3 still running | 327 of 327 |
| Driver matrix | 39 drivers, 0 open gaps, 2 with a reason | not measured |
| Models twin-checked / hardware-compared | 41 of 42 / 0 | 39 / 0 |

## New decisions
- None.

## Risks and open points
- Nothing has been compared with hardware → 5/03, needs the owner's boards.
- `eeprom24` is on a branch of verino-drivers, its main does not have it → the owner agrees to the merge.
- ESP32-C6: carrying our QEMU patches over is about 1100 lines by hand; esp-emulator works but is closed → the owner decides.

## Next
- 6/04b RFID reader, 6/04c touch controller, 6/04d motor driver chip.
- Needed from the user: yes or no to esp-emulator, the merge of the verino-drivers branch, which boards are at hand.
