# Phase 45 / 03 — An object made inside the app

**Why:** `vr::Pin led{...}` inside `VR_APP()` compiled and did nothing: no clock, no output, no word. Simora's chip setup line found it in the first try of a hand-written app.

**To do** (verino, simora)
- Verino: an object that is made after the start begins in its constructor (change note 0043), with a native test.
- `simora tool build_and_run`: `parts_after_actions`, when the last action tells no state of the parts (`outputs` is from before the actions).

**Done when:** such an app blinks on the Black Pill and the ESP32-C3; the workbench's examples run as before on four chip families.
