# Simora progress report — 2026-12-24 — phases 9 to 11 phase end

## Summary
The workbench's first use, then every pin, every kind of part and every Verino feature were tried on every board, by checks that run again in
Actions. What a board cannot do is now refused in words before the build. Main finding: each check that asked "every board" instead of
"one board" found faults that 568 green scenario pairs had not shown.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| Phase 9, first use of the workbench | f4d2d12 | results in view, examples with things to try, projects that survive, no request to another server |
| Phase 10, every pin and part | 4e289ad | STM32 timers in the workbench ran at 10 MHz (PWM 5 to 17 times too slow); the ESP32's ADC curve; docs/pins.md, docs/parts.md |
| Phase 11, every Verino feature | 3a69922 | counting pins, nRF52840 PPI and QDEC, ESP32-S3 sleep, STM32 streams above 20 kHz, settings on the F767 and RT1064 |
| 12/01 to 12/03 (phase 12 is active) | 6472b06 | CAN on the G4, F767, L432, RT1064 and ESP32 modules; sleep on the F767 |

## Measurements
| Metric | Value | Previous (phase 8 end) |
| --- | --- | --- |
| Unit tests | 654 passed, 6 skipped | 612 passed |
| Scenarios and twins that behave as they must | 571 of 571 pairs (Actions run 51543586402, cec7bdf) | 568 of 568 |
| Pin checks (interrupt, output, ADC, PWM) | 1701 of 1701 | not measured |
| Verino features on 22 boards | 188 ok, 10 refused with a reason, 0 failed (9 features) | not measured |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-027, T-028: every pin, part and feature on every board, or a refusal in words. T-029: no sleep on the i.MX RT1064 until a board is there.

## Risks and open points
- Nothing has been compared with hardware → 5/03. Sleep, flash and FDCAN models follow reference manuals only.
- In that run one workbench task failed once (a motor that stopped late in a slice kept turning); fixed in 348cc0c, 0 of 100 stops since.
- The full Actions run takes hours of runner time while the repository is public; when it is private again, minutes cost money.

## Next
- 12/04: gate of phase 12 with the full run on the last commit.
- Needed from the user: a first board (ESP32, ESP32-C3 or BlackPill F411) with one sensor; the publishing decision.
