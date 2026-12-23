# Simora progress report — 2026-12-23 — phase 6 interim 5

## Summary
The nRF52840 got driver evidence, the STM32G4 and C0 joined the engines and the workbench, and the i.MX RT1064 EVK is now a
workbench board. That step found an error in Renode's RT1064 ADC (right on channel 0 only); Simora's own model replaces it.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 6/05f nRF52840 drivers | 8761eaf | evidence for 41 of 42 drivers (ws2812 is ESP32 only) |
| 6/06a STM32G4 | 968cc07 | G474 rules, ADC, board, examples |
| 6/06b STM32C0 | 8721152 | C071 rules, ADC, board, examples |
| 6/06c RT1064 workbench | 65e01ca | pin solver on NXP's pin data, template, W5500, ADC model |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 599 passed, 6 skipped | 594 passed, 6 skipped |
| Scenarios and twins that behave as they must | 462 of 463 pairs (at 8761eaf, before the G4, C0 and RT1064 steps) | 418 of 418 pairs |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- None lasting. Step 6/07 was added: driver evidence on the G4 and the C0.

## Risks and open points
- net_time on the ESP32-C3 failed once on Actions and passed 8 of 8 here; cause not found → a repeat run is under way.
- The full set has not finished since the G4, C0 and RT1064 changes; only the affected pairs ran → run it with 07.
- Verino's RT1064 backend does not write the pad multiplexer: it runs in Simora, not on a real EVK → Verino plan C-65.
- Nothing has been compared with hardware → 5/03, needs the owner's boards.

## Next
- 6/07 drivers on the G4 and the C0; 5/03 as soon as a board is there.
- Needed from the user: boards at hand; whether verino and verino-drivers stay public (Apache-2.0 today).
