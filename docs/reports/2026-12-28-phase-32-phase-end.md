# Simora progress report — 2026-12-28 — phase 32 phase end

## Summary
Simora installs with three commands, without a compiler, `sudo` or a checkout: `pip install <wheel>`, `simora setup`, `simora init`. They were run on empty Linux systems (x86-64 and arm64),
in WSL2 on Windows and on a Mac with an Apple chip. Three newcomers with only the start page reached a green run and a red twin in 42 to 96 seconds.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 32/01 QEMU without a compiler | 2c2502d 9360302 | an archive with its libraries, licences and source; no esptool needed to run |
| 32/02 one command | f234ae9 156aa48 | the wheel, `simora setup`, `simora doctor` |
| 32/03a arm64, Windows | c95dc74 | also the live page, opened from Windows |
| 32/03b macOS | 2b223e0 | Renode from its .dmg, QEMU packed with Homebrew's libraries inside |
| 32/04 newcomers, gate | 2648500 | `simora docs`, a clearer start page; this report |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 52336536084) | 990, none failed | 990, none failed |
| Jobs of that run | 30 of 31 green, the last one still going | 30 of 31 |
| Unit tests | 1262 passed, 6 skipped | 1258 passed, 6 skipped |
| Systems with the three commands, two projects and twins | 10 (4 Linux on x86-64, 4 on arm64, WSL2, macOS 15) | 4 (one project) |
| Download, without PlatformIO | about 75 MB; `simora setup` 1 to 5 s on Actions | same |
| Newcomers: green / red twin | 40/42, 75/81, 94/96 s | 82/91, 178/184, 108/121 s (31/05, other projects in part) |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- T-052: how Simora reaches its users' computers.

## Risks and open points
- The newcomers were agents and had PlatformIO's compilers already; a first build fetches 2 GB (STM32) to 8 GB (with ESP32).
- Not possible: Windows without WSL2, Intel Macs, the simulated Wi-Fi on a Mac. Waiting for a debugger on a Mac was written but not tried.
- The programs in the Mac archive are signed ad hoc only: fetched with a browser, macOS may refuse them; `simora setup` was what was tried.
- Nothing has been compared with hardware → 5/03.

## Next
- Phase 34, what the newcomers missed: MPU-6500/9250, what stopped the firmware in `simora init`, I2C by hand. Or Nuvoton M480 first.
- Needed from the user: where the wheel and the archives are served; the order of the next phase; a first board.
