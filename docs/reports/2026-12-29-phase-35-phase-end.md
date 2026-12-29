# Simora progress report — 2026-12-29 — phase 35 phase end

## Summary
Three things that newcomers met first now work: the newer MPU parts, a first run that says what stopped the firmware, and I2C on two pins driven by hand. Verino's drivers run on the
i.MX RT1064 too. Version 0.3.0. The main finding is one of ours: a correction in Verino broke the HC-SR04 on the RT1064, and our evidence did not show it, because it was taken with firmwares
built before that correction. The runs on Actions found it.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 35/01 IMU family | 40c9595 | MPU-6500 and MPU-9250; `simora models` prints a part's identity |
| 35/02 first run | 2e7b9fe | names the I2C address that nobody answered and, on Cortex-M, the endless loop |
| 35/03 software I2C | cf3e90d | U8g2 and XantoI2C unchanged on seven boards |
| 35/04 Verino on the RT1064 | f578e05 | 46 of 47 drivers have evidence there, the last one a reason |
| 35/05 gate | af86c7b | version 0.3.0, the full run, evidence refuses a firmware older than its sources |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52554138890) | 1095, one failed (gpio-sonar on the RT1064), corrected in verino dd6766f, run again as 52579532038 | 1068, none failed |
| Jobs of that run | 31 of 32 green, the red one for that pair | 30 of 31 green |
| RT1064 pairs built and run again here on dd6766f | 60 of 60 | - |
| Unit tests | 1297 passed, 6 skipped | 1276 passed, 6 skipped |
| Models twin-checked / hardware-compared | 51 / 0 | 49 / 0 |

## New decisions
- T-055: phase 36 brings Verino to the NuMicro M031/M032; its PlatformIO platform goes to Verino under Apache-2.0.
- T-056: every PlatformIO platform has one version in all three repositories; builds run without its telemetry.

## Risks and open points
- Nothing has been compared with hardware → 5/03 waits for a first board.
- Evidence recorded before this gate was not guarded against old firmwares; every pair behind it is built from scratch in each full run.
- Software I2C: no clock stretching, held bus or clock rate, and the workbench page does not offer it; `vr::sleep` is missing on the RT1064 (T-029).

## Next
- Phase 36: 01 first app, 02 buses, 03 signals, 04 workbench, 05 drivers, 06 gate.
- Needed from the user: where the wheel and the archives are served; a first board.
