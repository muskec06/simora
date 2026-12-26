# Simora progress report — 2026-12-26 — phase 26 phase end

## Summary
The workbench has what scenarios had: signals on sensors and ADC pins, the life of the flash, and updates over the air that are broken on purpose. The full run is green
in every job. Main finding: nine tasks the assistant had never seen showed gaps in our own prompt and one fault in Verino
(the simulated network took the I2C clock pin of the ESP32-C3), so features that work alone do not always work together; phase 27 begins there.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 26/03 updates in the workbench | f20d701 | power cut, server stop, damaged byte, a version that never confirms; QEMU's interrupt matrix repaired (patch 0024) |
| 26/04 held-out tasks | 769a18d | nine new tasks with twins: signals, flash life, updates, a second core |
| 26/05 gate | 2d6dfde | full run 51919901682 on 6d2f581 |

## Measurements
| Metric | Value | Previous (phase 25 end) |
| --- | --- | --- |
| Unit tests | 927 passed, 6 skipped | 913 |
| Scenarios and twins that behave as they must | 844 of 844 pairs | 836 of 840 |
| Part tasks | 539 of 539, 7 not offered | the same |
| Verino features on 24 boards / pin checks | 289 yes, 23 refused / 1804 of 1804 | the same |
| Evaluation tasks | 66 | 57 |
| Assistant on tasks it had not seen (Haiku, one run each) | 5 of 6; after the fixes 3 of 3 on fresh ones | not measured |
| Models twin-checked / hardware-compared | 49 / 0 | 49 / 0 |

## New decisions
- T-044: phase 27: features together, saved inputs, speed of apps with a network.

## Risks and open points
- Nothing has been compared with hardware → 5/03.
- The assistant's numbers are one run a task: they show gaps, not a rate.
- ESP32 apps with a network run at about a third of real time → 27/03.

## Next
- 27/01 features together, 27/02 a saved project keeps its inputs, 27/03 speed of apps with a network, 27/04 gate.
- Needed from the user: a first board with the vibration sensor; whether the Verino repositories stay public; merged branches deleted.
