# Simora progress report — 2026-12-24 — phase 17 phase end

## Summary
`simora stress` finds what an app does when each part fails, with no scenario to write, and the workbench has it as one button. Our own examples and
drivers went through it first: the network over a W5500 and six drivers for outputs now come back by themselves, and no example stops for good.
The full run had one red job of 25: a power cut never worked on the Blue Pill. It is fixed and that task passes in a local run; the job itself was not run again.

## Finished steps (since the last report)
| Step | Commit | One sentence |
| --- | --- | --- |
| 17/03a, 03b examples, network | 357f8af | 16 runs of six examples pass on C3, C6 and BlackPill; Verino b703553: a W5500 without cable, wires or power comes back |
| 17/03c drivers | d3047f3 | 31 of 31 drivers work when their part comes late; verino-drivers fddce54 writes modes, levels and channels again |
| 17/04 gate | see STATUS | full run 51640309812; the F103's power cut fixed in 76b6cda |

## Measurements
| Metric | Value | Previous (phase 16 end) |
| --- | --- | --- |
| Unit tests | 731 passed, 6 skipped | 730 passed |
| Scenarios and twins that behave as they must | 664 of 664 pairs (Actions run 51640309812, cb77e4c) | 658 of 658 |
| Part tasks | 494 of 500 in the run, 5 not offered, 1 failed; that one passes since 76b6cda | 475 of 480 |
| Verino features on 23 boards / pin checks | 267 yes, 9 refused / 1759 of 1759 | the same |
| `simora stress`, five kinds of app on four boards | 20 of 20 named rightly | the same, local |
| Workbench examples under every failure | 16 of 16 pass | most stopped for good |
| Drivers whose part comes late | 31 of 31 by themselves | not measured |
| Models twin-checked / hardware-compared | 44 of 45 / 0 | 44 of 45 / 0 |

## New decisions
- T-035: phase 18 is the stuck I2C bus. Verino has no recovery for it today.

## Risks and open points
- Nothing has been compared with hardware → 5/03. RAM is zero after a simulated power cut, on a chip it is random (docs/limits.md).
- A driver cannot see a loss of power that happens between two of its calls; only the MCP23S17 and the W5500 are asked first.

## Next
- 18/01 a stuck bus in a scenario, 18/02 Verino frees the bus, 18/03 in stress and the workbench.
- Needed from the user: a first board with one sensor; the publishing decision.
