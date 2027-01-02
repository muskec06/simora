# Simora progress report — 2027-01-02 — phases 46 and 47 phase end

## Summary
Simora runs firmware for Microchip's SAM D21 (Arduino Zero) as it is, and the board has all that the others have: workbench, `init`, `pio run -t simulate`, Verino and its drivers.
Phase 46's gate is taken with this one; its own CubeMX project (46/04) waits for the owner. Main finding: the new board found faults that every older board had hidden by luck, such as PWM channels given by the order of begin().

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 47/05 | d089e58 | Verino on the SAM D21: everything but CAN, which the chip does not have |
| 47/06 | 72ee319 | The Zero on the page; 46 of 47 drivers with their twins; a held bus, TM1637, core speed, main's stack mended |
| 47/07 | 32a5aa1 | The full run found two more: SPI bytes without a part were not told on the SAM D21, a twin named the wrong step |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1402 passed, 6 skipped | 1400 |
| Scenario pairs on Actions (run 53261830918) | 1399 right; the one wrong had a wrong step number in its twin and passes again | 1323 |
| Verino features on the Zero | 13 yes, 2 not there (CAN, Bluetooth LE) | none |
| Parts tasks | 26 on 23 boards | 26 on 22 |
| Pins of the Zero as input, output, analog, PWM | 21, 22, 12, 18; all right | none |
| Drivers whose part fails | 35 on 8 boards, no gap | 7 boards |
| Models twin-checked / hardware-compared | 52 / 0 | 52 / 0 |

## New decisions
- None. Version 0.14.0 covers phases 46 and 47.

## Risks and open points
- No byte of the SAM D21 was compared with a chip → phase 5, needs a board.
- `shift-digit` on the ESP32-C5 failed once on Actions and not in 64 local runs; the cause is unknown → the log now tells the reason, look at the next full run.
- The analog comparator, USB, touch and I2S of the SAM D21 are missing → on demand (T-060); docs/limits.md says so.

## Next
- Phase 48: every driver's own evidence on the ESP32-S3 and C5, the i.MX RT's line times.
- Needed from the user: nothing; a CubeMX project of your own would open 46/04.
