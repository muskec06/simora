# Simora progress report — 2027-01-01 — phases 42 to 45 phase end

## Summary
One full run closes four phases: a falling supply and a stretched clock (42), an app that is warned and a bus that is held (43), bytes that take their time (44), the console over USB (45).
From here right firmware comes before exact times (T-060); the workbench tells a use that is too early instead of refusing it (T-061, phase 46).

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 42/01 to 42/04 | c26613f to fb0dcbc | `supply` on the STM32, ESP32 family and nRF52840, on the page and in stress; SCL held on the chips' own units |
| 43/01 to 43/04 | dea0600 to 3f72aa7 | M031 comparators, a part that holds SDA or SCL inside a transfer, an example for the power warning |
| 44/01 to 44/04 | 277eaa7 to 22501b4 | UART bytes at their baud rate, RS-485 direction pin `de`, services with a `baud` of their own, an overrun is named |
| 45/01 to 45/07 | 71f8629 to acf8580 | `uart: usb` on the ESP32-C3, S3, C5 and C6 and on STM32 F1, F4, L4, G4, G0B1 and C071 (the C5 itself not run), the cable as a step and on the page, TinyUSB as a second judge |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Scenario pairs on Actions (run 53134565374, acf8580) | 1281 right, none wrong, none left out | 1184 right, 2 twins not run |
| Jobs of that run | 32 of 33 green; the page job red for a select box too narrow, mended, judged again by run 53146784277 | 32 of 33 green |
| The two runs before it (53101904470, 53120216205) | 30 and 28 of 33 green: narrow times, then one real fault | |
| Unit tests (Simora / Verino) | 1360 passed, 6 skipped / 311 | 1331 passed, 6 skipped / 311 |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## What the steps found
- TinyUSB found in its first run an interrupt of the USB unit that stayed on, which ST's driver never notices.
- With UART bytes in time a boot log moves the app by some ten ms; four scenarios and one page check had no margin for that.

- The full run found a fault of 45/05: after it every restart of an STM32F4 read as a power-on, because Renode keeps one read hook per unit. The reset scenarios of the F4 had not been run in that step.
- The new timing switch of the page (46/01) was a few pixels too narrow for its text; the two page checks that say so had not been run in that step.

## New decisions
- T-060: right firmware before exact times. T-061: the workbench starts with `timing: warn`; scenarios and CI stay strict.

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- USB of the F7, H7 and the S3's OTG unit, and CubeMX's own CDC, are not modelled or not tried → 46/04.

## Next
- 46/02 margins in scenarios, 03 well-known libraries unchanged, 04 a project from CubeMX, 05 gate.
- Needed from the user: a project of your own made with CubeMX would serve 46/04 best; where the wheel and the QEMU archives are served stays open.
