# Simora progress report — 2026-12-30 — phase 36 interim

## Summary
Verino runs on Nuvoton's M032 (NuMaker-M032SE) with everything the chip has: pins, buses, W5500, analog, PWM, settings, watchdog, sleep and FreeRTOS.
All of it was checked in Simora only. The simulator showed two faults in the new code: samples reported before the first one, and a clock selection written to the wrong bits.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 36/01 first app | 55e5d64 | Backend, PlatformIO platform and pin table; timer, button, gps |
| 36/02 buses | 9e67b61 | I2C, SPI and Ethernet over a W5500, with broken buses |
| 36/03a signals | 46b3cf7 | Analog, sampling stream, PWM, encoder and counter |
| 36/03b settings, sleep | 2f875d0 | Settings in flash, watchdog, light and deep sleep, FreeRTOS |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests (Simora / Verino) | 1298 / 231 and 159 native | 1297 / not noted |
| Scenario pairs on Actions for 36/02 and 36/03a | 173, none failed | - |
| M032SE examples of Verino with a pair | 13 | 0 |
| Flash: smallest and largest example | 8.8 KB (watchdog), 17.1 KB (rtos) of 128 | - |
| `millis()` after 1.9 s of flash erasing and 2.3 s of sleep | less than 1 ms off | - |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- None with a T number. The watchdog takes the next longer of the chip's nine intervals; deep sleep is Power-down mode and a restart.

## Risks and open points
- No board has run it: SCL low time at 400 kHz (1.25 us, 1.3 asked), the oscillators' spread and sleep current need one → owner: boards.
- 16 KB of RAM: an app with several tasks fills it soon → 36/04 has to say so in the workbench.
- `%f` in log lines costs 3 KB on the Cortex-M0.

## Next
- 36/04 the board in the workbench, 36/05 drivers, 36/06 phase gate.
- Needed from the user: nothing now; a NuMaker-M032SE would allow the first comparison.
