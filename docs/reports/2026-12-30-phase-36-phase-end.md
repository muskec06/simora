# Simora progress report — 2026-12-30 — phase 36 phase end

## Summary
Verino, its drivers and the workbench now cover Nuvoton's M031/M032 (NuMaker-M032SE) as they cover the other chips; no driver had to change. Version 0.4.0.
Four faults of ours came up on the way: a DS18B20 did not see the open-drain output of these chips; the workbench could not start this board after another Renode board;
`simora init` could propose a wrong I2C bus; from a checkout, each page that opened waited 6 to 8 s. All four are mended. Everything was checked in Simora only.

## Finished steps (since the interim report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 36/04 workbench | 7db45a2 | Pin solver, starter, examples and tasks for the board; pin parts see its open-drain pins |
| 36/05 drivers | 0732ece | 46 of 47 drivers with their twins, 35 of them unplugged and back |
| 36/06 gate | ae8e997 | version 0.4.0, the full run, phase 37's table |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52756780223, f8d4ad8) | 1149, none failed | 1095, one failed |
| Jobs of that run | 31 of 32 green; the page check passed after its mend (run 52777095166, ae8e997) | 29 of 32 green |
| Four workbench pages opened at once, from a checkout | 0.75 s | 30.7 s |
| Unit tests (Simora / Verino) | 1304 passed, 6 skipped / 273 | 1297 passed / 231 |
| M032SE in the workbench | 11 examples, 13 features (2 refused), 26 tasks, 68 pin checks | - |
| 35 drivers in one firmware on the M032 | 35.4 KB of flash, 3.2 KB of RAM | - |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- T-057: phase 37; a driver's manifest names what it needs and the pin solver reads it.

## Risks and open points
- No board has run it: SCL low time at 400 kHz (1.25 us, 1.3 asked) and the oscillators' spread need one → owner: boards.
- The PlatformIO platform has no upload: Nuvoton's own tool puts the binary on the board.
- 16 KB of RAM: an app with several tasks fills it soon.

## Next
- Phase 37: 01 driver needs, 02 pins from drivers, 03 one app for every chip, 04 run what changed, 05 gate.
- Needed from the user: a NuMaker-M032SE would allow the first comparison; where the wheel and the archives are served.
