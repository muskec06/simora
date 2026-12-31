# Phase 40 / 03 — Verino's STM32 scenarios without fixed clocks

About 230 scenario files in Verino still fix `systick_hz` and `timer_hz`. The units have followed the firmware's own clock setup since phase 33; a fixed value hides a wrong PLL and makes
SysTick too fast until the PLL runs (39/01).

**To do** (verino, simora)
- Take the keys out with a tool, first on one example per family, then everywhere; the generators and templates that write them too, and simora/appboards.py.
- A pair that fails without them is a finding: mend the cause, do not put the key back without a reason in the file.

**Done when:** no scenario of Verino and no board of the workbench sets them without a reason written next to it, and a full run is green.
**Out of scope:** boards whose platform is not generated (F767, H743), if they need the keys.
