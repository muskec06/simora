# Simora progress report — 2026-12-24 — phases 15 and 16 phase end

## Summary
Both phases closed with one full Actions run, green at the first attempt. The wait for the first run in the workbench is measured and hidden by
building ahead; parts can fail (unplugged, disturbed, without power) in scenarios and in the workbench, and all 31 driver parts were checked that way.
Main finding: six of 31 drivers gave made-up values after a loose cable, and our own examples stopped for good when a part was missing at power-up.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 16/01, 02 faults, workbench | 7b168dc | scenario step `fault`, "Wires" on each part, tool, task sensor-loss |
| 16/03 drivers | 4721c0f | one firmware with 31 drivers against every fault; verino-drivers ecfd947 fixes twelve and three |
| 16/04 power-cut | 4721c0f | scenario step `power: cycle` on three engines; flash, EEPROM and cards stay |
| 15/03, 16/05 gates | see STATUS | full run; docs/parts.md written from its logs |
| 17/01 stress | 5459217 | `simora stress`: every failure against an app, with no scenario to write |
| 17/02 workbench | 2f5dfc9 | "Try failures" and a power button; tools and a check for the assistant |

## Measurements
| Metric | Value | Previous (phase 14 end) |
| --- | --- | --- |
| Unit tests | 730 passed, 6 skipped | 662 passed |
| Scenarios and twins that behave as they must | 658 of 658 pairs (Actions run 51613228584, e44424f) | 639 of 639 |
| Verino features (12) on 23 boards | 267 yes, 9 refused with a reason | the same |
| Pin checks / part tasks | 1759 of 1759 / 475 of 480, 5 not offered | 1759 / 455 of 460 |
| Projects saved from the page, built without Simora | 23 of 23 boards | one failed in the run before |
| Drivers with a gap under faults | 0 of 31 | six gave made-up values |
| `simora stress`, five kinds of app on four boards | 20 of 20 named rightly | not there |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-034: phase 17 is `simora stress`; examples report a missing part and go on.

## Risks and open points
- Nothing has been compared with hardware → 5/03. RAM is zero after a simulated power cut, on a chip it is random (docs/limits.md).
- The drivers' own examples in verino-drivers still stop with `fatal` when their part is missing.

## Next
- 17/03b (the network over a W5500 comes back), 17/04 gate.
- Needed from the user: a first board with one sensor; the publishing decision.
