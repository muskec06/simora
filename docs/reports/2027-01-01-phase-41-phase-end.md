# Simora progress report — 2027-01-01 — phase 41 phase end

## Summary
Phase 41 is closed: no board needs a fixed clock any more, neither in Verino's scenarios nor in Simora's own; a part can hold SDA or SCL of an I2C bus that the firmware drives by hand;
the M031 wakes by its RTC and by a falling supply, and a scenario can set that supply.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 41/01 F767 and H743 | 7ac4717, verino 9057a8e | both follow the clocks their firmware sets; a wrong PLL shows |
| 41/02 spikes without fixed clocks | 9747a9b | 704 scenarios without the keys, a test keeps them out |
| 41/03 software I2C that is held | 722b587 | `stuck` and the new `stretching` on Renode and QEMU, in the page and in `simora stress` |
| 41/04 M031 waking | 737dfe5, 54a6385 | RTC alarm and tick, brown-out, low voltage reset, band gap, the step `supply` |
| 41/05 gate | 79910b8 | full run, version 0.9.0, phase 42's steps |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 53066207417, 84cc5d3) | 1184 right, 2 twins not run: their names matched no scenario | 1168, none failed |
| Jobs of that run | 32 of 33 green; the last one, with both twins renamed, green in run 53080049444 (115 Nuvoton pairs) | 32 of 33 green |
| 1 kHz with three quarters of the PLL (F767 / H743) | 750 / 740 Hz, as the formula says | not seen |
| M031 alarms set 5 s and 15 s ahead | seen at 5.02 and 15.02 s | not modelled |
| Unit tests (Simora / Verino) | 1331 passed, 6 skipped / 311 | 1324 passed, 6 skipped / 311 |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## What the steps found
- The F767 and H743 could follow their clocks since phase 31; only the keys, given everywhere, hid it.
- An ADC of the M031 that is opened before it is powered waits a second for its calibration; the failure names it now.
- A twin whose name matches no scenario was only found on Actions; a unit test finds it now.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- `supply` works on the M031/M032 only → 42/01 and 42/02. A stretched clock on the chips' own I2C units is not modelled → 42/04.

## Next
- 42/01 the supply on the STM32, 02 on the ESP32 family and the nRF52840, 03 on the workbench and in stress, 04 a stretched clock on the I2C units, 05 gate.
- Needed from the user: nothing now; where the wheel and the QEMU archives are served stays open.
