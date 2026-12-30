# Simora progress report — 2026-12-30 — phase 37 interim

## Summary
A Verino driver now says which parts of the Core and which pins it needs, and the pin solver works from that. Three example apps are one source for every chip.
Skipping scenarios whose firmware did not change was measured first and dropped: a full run spends its time building, not running.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 37/01 driver needs | verino c9fafba | `uses` in 48 manifests written by a tool, `pins` in 19 by hand, both checked |
| 37/02 pins from drivers | verino d1f4ee1 | `devices:` in verino.yaml is enough for the pin solver, without a pin list |
| 37/03 one app, every chip | verino f545a75 | button, sleep and settings have no chip `#if` left; a rule keeps it so |
| 37/04 run what changed | 86081ac | Stopped at the measurement; no pair is skipped (T-058) |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests (Simora / Verino) | 1304 / 273 and 160 native | 1304 / 273 |
| Scenarios and twins that behave as they must (Actions) | 1149 pairs, none failed | 1149, none failed |
| Share of a full scenario run in which a build goes on | 88 % | not measured |
| ESP-IDF builds in it | 307 of about 79 s | not measured |
| Models twin-checked / hardware-compared | 51 / 0 | 51 / 0 |

## New decisions
- T-058: no scenario pair is skipped by the hash of its firmware (changes the last sentence of T-057).

## Risks and open points
- No board has run any of it → owner: boards (5/03).
- A full run costs about 9.5 hours of machine time in the scenario jobs; a build cache is the only large saving, not tried → next phase.
- A driver is still named twice, in `drivers:` and `devices:` → open question in Verino's change note 0039.

## Next
- 37/05 phase gate: full Actions run, phase report, next phase's steps.
- Needed from the user: nothing now.
