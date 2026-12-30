# Simora progress report — 2026-12-30 — phase 36 phase end

## Summary
Verino, its drivers and the workbench now cover Nuvoton's M031/M032 (NuMaker-M032SE) as they cover the other chips; no driver had to change. Version 0.4.0.
The main finding is one of ours: a DS18B20 in the simulator did not see the open-drain output of these chips. An evaluation task showed it. Everything was checked in Simora only.

## Finished steps (since the interim report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 36/04 workbench | 7db45a2 | Pin solver, starter, examples and tasks for the board; pin parts see its open-drain pins |
| 36/05 drivers | 0732ece | 46 of 47 drivers with their twins, 35 of them unplugged and back |
| 36/06 gate | open | version 0.4.0, the full run, phase 37's table |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52731843981) | still running | 1095, one failed |
| Jobs of that run | still running | 31 of 32 green |
| Unit tests (Simora / Verino) | 1300 passed, 6 skipped / 239 | 1297 passed / 231 |
| M032SE in the workbench | 11 examples, 13 features (2 refused), 26 tasks, 68 pin checks | - |
| 35 drivers in one firmware on the M032 | 35.4 KB of flash, 3.2 KB of RAM | - |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- T-057: phase 37; a driver's manifest names what it needs and the pin solver reads it.

## Risks and open points
- `first-use (missing)` failed once in the full run (ESP-IDF on the ESP32-C3), 22 runs here passed: not explained yet, repeats are waiting.
- No board has run it: SCL low time at 400 kHz (1.25 us, 1.3 asked) and the oscillators' spread need one → owner: boards.
- The PlatformIO platform has no upload: Nuvoton's own tool puts the binary on the board.
- 16 KB of RAM: an app with several tasks fills it soon.

## Next
- Phase 37: 01 driver needs, 02 pins from drivers, 03 one app for every chip, 04 run what changed, 05 gate.
- Needed from the user: a NuMaker-M032SE would allow the first comparison; where the wheel and the archives are served.
