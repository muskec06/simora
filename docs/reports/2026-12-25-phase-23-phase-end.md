# Simora progress report — 2026-12-25 — phase 23 phase end

## Summary
Boards compute no faster than their chips, and a part that is clocked faster than its data sheet fails on SPI and I2C. A product can be set up from a phone over
Bluetooth LE in the workbench, and the assistant can hold that phone. The full run is green at the first attempt. Phase 24 is nearly done: Simora counts flash
erases and says how long the flash lasts, and tries updates that are interrupted. It found that Verino's settings store erased every sector twice.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 23/04 set-up by phone | 1141c75 | Wi-Fi and Bluetooth LE in one workbench app; tool `phone`, an evaluation task |
| 23/05 gate | 8295a41 | full run 51774927148 |
| 24/01 flash wear | d540c6f | erases on Renode and QEMU give the life of the flash; `flash_years` fails a run |
| 24/02 interrupted updates | e0060df | power off, server stops, damaged image, new version hangs: on up to four ESP32 chips |
| 24/03 stress and flash | cc50adb | findings `wear` and values lost at an erase; QEMU slices end in time |

## Measurements
| Metric | Value | Previous (phase 22 end) |
| --- | --- | --- |
| Scenarios and twins that behave as they must | 801 of 801 pairs (8295a41) | 775 of 775 |
| Part tasks | 539 of 539, 7 not offered | 518 of 518, 7 not offered |
| Verino features on 24 boards / pin checks | 289 yes, 23 refused / 1804 of 1804 | 279 yes, 9 refused / the same |
| `simora stress`, kinds of app / workbench examples | 20 of 20 / 16 of 16 | the same |
| Kinds of app that keep a number (24/03, run here) | 6 of 6 | not measured |
| Time between erases, 1000 bytes every 20 ms, STM32G0 | 0.28 s, as the formula | not measured |
| Models hardware-compared | 0 | 0 |

## New decisions
- T-041: phase 24 is updates and flash life.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- Flash wear is not seen on esp-emulator (ESP32-C5, C6), and an app that saves rarely must run longer (docs/limits.md, docs/stress.md).
- QEMU patch 0021 changes where a slice ends: only the touched scenarios ran here; the full run 51786814067 on 3f3d748 is started, its result is open.

## Next
- 24/04 gate with that run, then the next phase.
- Needed from the user: a first board with one sensor; whether the Verino repositories stay public; the merged branches on GitHub deleted.
