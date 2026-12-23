# Simora progress report — 2026-12-23 — phase 6 interim 3

## Summary
Three new kinds of parts (RFID reader, touch controller, motor driver chip) run on seven boards each, from driver to
workbench. The nRF52840 was measured before any backend work: Renode covers its old bus units, not the ones with DMA that new
firmware should use. Simora needs about 1,500 lines of models for parity, 850 of them before a Verino backend can start.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 6/04b RFID | 3635f16 | MFRC522 driver and model with cards, a card control in the workbench |
| 6/04c touch | 5f0d369 | XPT2046 driver and model; a press on the simulated display reaches the firmware |
| 6/04d motor driver | dfe4b60 | DRV8830 driver and model with a motor behind it; scenarios can check a motor's speed |
| 6/05a nRF52840 gaps | f88a96f | register-level probe with a failing twin, gap list with sizes |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 580 passed, 6 skipped | 530 passed, 6 skipped |
| Scenarios and twins that behave as they must | 418 of 418 pairs (run 51294487306, with 6/04c; the run with 6/04d is going) | 404 of 404 pairs |
| Evaluation tasks (reference passes, broken app fails) | 50 | 47 |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 41 of 42 / 0 |

## New decisions
- T-024: on the nRF52840 Verino uses the units with DMA; Simora models what Renode lacks for them.

## Risks and open points
- Nothing has been compared with hardware → 5/03, needs the owner's boards.
- verino-drivers' CI starts no jobs → owner checks the Actions billing; until then its checks run by hand.
- The nRF52840 costs a new Verino backend (others: 770 to 2,300 lines) → the owner may put 6/06 (more STM32) first.

## Next
- 6/05b nRF52840 models, 05c Verino backend, 05d ADC, PWM and workbench; then 6/06 more STM32.
- Needed from the user: a push to verino for 05c, boards at hand.
