# Phase 41 / 04 — The M031 wakes by RTC and by a falling supply

Of the M031's wake-up sources RTC, brown-out and the comparator are not modelled (docs/limits.md); a battery device needs the first two.

**To do** (simora)
- The RTC alarm and tick as wake-up sources; the brown-out detector with interrupt and reset, driven by the supply voltage: a new step `supply: 2.4`.
- Nuvoton's own samples run unchanged, with twins.

**Done when:** the samples for RTC waking and brown-out pass at the times that the formula gives, and their twins fail.
