# Simora progress report — 2026-12-23 — phase 6 interim 4

## Summary
The nRF52840 went from "measured" to a workbench board: Simora models the bus units with DMA, ADC, PWM, flash and power, and
Verino has a backend with buses, timers, ADC, PWM and Ethernet over a W5500. Its bus drivers have no evidence there yet (05f).

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 6/05b models | ff08cc9 | TWIM, SPIM, clock, flash controller, FICR for the nRF52840 |
| 6/05c backend | d833526 | Verino's nRF52 backend, UARTE model, examples with twins |
| 6/05d analog | 53ef380 | SAADC and PWM models; `AnalogIn` and `Pwm` in Verino |
| 6/05e workbench | 9db04b1 | board, pin solver, template, one task; two display errors of the live session fixed |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 594 passed, 6 skipped | 580 passed, 6 skipped |
| Scenarios and twins that behave as they must | not run as a whole; the 4 new nRF52840 pairs do | 418 of 418 pairs |
| Evaluation tasks | 51 (the new one: reference passes, broken app fails) | 50 |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- None.

## Risks and open points
- Nothing has been compared with hardware → 5/03, needs the owner's boards.
- The full scenario set has not run since 05b, and shared code changed (pin parts, live session) → run it at the end of 05f.
- verino's CI starts no jobs → owner checks the Actions billing; until then its checks run by hand.

## Next
- 6/05f drivers on the nRF52840, then 6/06 more STM32.
- Needed from the user: a word to merge verino's branch `claude/nrf52840-backend`; boards at hand.
