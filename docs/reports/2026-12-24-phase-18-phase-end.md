# Simora progress report — 2026-12-24 — phase 18 phase end

## Summary
A part that is cut off in the middle of a read holds the I2C bus until the power goes, and Verino had no way out. Scenarios, `simora stress` and the
workbench can now show it on the ten kinds of chip that Renode runs, and vr::I2c frees the bus by itself: the app does not even see an error.
The full run had one red job of 25: a twin on the ESP32-S3 did not start, in the simulator's own set-up. It passed when the job ran again; the likely cause is fixed.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 18/01 a held bus in scenarios | eeb9ed5 | `fault: {part: stuck}`: SDA low until nine clocks came; eight STM32 families, nRF52840, i.MX RT1064 |
| 18/02 Verino frees the bus | eeb9ed5 | Verino 882f017, docs/changes/0031: nine clocks, a STOP, the transfer once more |
| 18/03 stress and workbench | eeb9ed5 | trial "<part> holds <bus>", "Wires: Holds bus" |
| 18/04 gate | see STATUS | full run 51664685910 |

## Measurements
| Metric | Value | Previous (phase 17 end) |
| --- | --- | --- |
| Unit tests | 744 passed, 6 skipped | 731 passed |
| Scenarios and twins that behave as they must | 676 of 676 pairs (66e484c), one of them in the second attempt | 664 of 664 |
| Part tasks | 495 of 495, 5 not offered | 494 of 500 |
| Verino features on 23 boards / pin checks | 267 yes, 9 refused / 1759 of 1759 | the same |
| `simora stress`, five kinds of app / workbench examples | 20 of 20 / 16 of 16 | the same |
| The BlackPill app of spikes/stress on a held bus | Verino before 0031: lost; with 0031: ok | not measured |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-036: phase 19 is what shows only after weeks or on a cold start: the clock after 49.7 days, and RAM that is not zero.

## Risks and open points
- Nothing has been compared with hardware → 5/03. What the nRF52840's TWIM does on a held bus is not in its specification; the model waits.
- ESP32 family: a held bus is not simulated. ESP-IDF's driver has code for it, which was read, not run (docs/limits.md).

## Next
- 19/02 Verino and the drivers across the turn of the clock, 19/03 RAM that is not zero at power-up.
- Needed from the user: a first board with one sensor; the publishing decision.
