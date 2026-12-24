# Phase 16 / 04 — Power cut

**Goal:** a scenario cuts the board's power and expects what is left after the restart (settings, files, retained state).

**To do**
- Step `power: off | on` or one `power: cycle`: RAM and peripherals from reset, flash and external memories as they were, on each engine.
- The settings-stress spike cuts the power while it writes.

**Done when:** pairs pass on QEMU and Renode boards; esp-emulator works or the reason is in docs/limits.md.

**Out of scope:** brown-out detection, slow supply ramps.
