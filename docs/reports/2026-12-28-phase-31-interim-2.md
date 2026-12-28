# Simora progress report — 2026-12-28 — phase 31 interim 2

## Summary
A customer's folder now runs without a line of Simora in it: `simora init` writes a scenario and its twin, `simora app --project` opens the live page. Simora reads from the chip's
registers which pins and buses the firmware set up, so the user does not type them twice. The main finding: what stopped a foreign project was Simora's own assumptions, not its models.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 31/03 start from a folder | 98453d8 | PlatformIO, ESP-IDF, CubeMX folders or an ELF file become a scenario with a twin |
| 31/04a own project in the workbench | c622077 | its own build, a copy of its firmware live, parts on any pin |
| 31/04b own buses and pins | ccb0d7e | the firmware's pins are offered first, an I2C module goes to its own bus |
| 31/04c the rest | 198f79f | SPI modules, parts with several pins, the firmware's own Wi-Fi network, the battery tab |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1141 passed, 6 skipped | 1079 passed, 6 skipped |
| Own projects started without an edit (checks/init_projects.py) | 11 PlatformIO and ESP-IDF on Actions, with twins | none |
| Own projects on the page, with twins (checks/own_page.py) | 6 of 6 | none |
| Pin scan against the cores' own pins (checks/pin_scan.py) | 14 of 14 boards | none |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## Found and mended
- Renode wiped STM32duino's `.noinit` memory at a reset and made its stack look full; a space in a folder's name stopped Renode.
- The page hid every line of a firmware that did not log like Verino, and refused pins that the user's board really uses.
- Two first PlatformIO calls at once on a new computer break each other (PlatformIO's fault; the checks now do the first one alone).

## New decisions
- None (T-048 stands).

## Risks and open points
- CubeMX was tried with a hand-written .ioc, not with a project that CubeMX itself wrote.
- Arduino on the nRF52840 runs far slower than real time on the live page (its `delay()`); a chip without a board on the page is refused there, not in `simora init`.
- Nothing has been compared with hardware → 5/03.

## Next
- 31/05 first user, 31/06 gate and the phase report.
- Needed from the user: a first board; whether the Verino repositories stay public; merged branches deleted.
