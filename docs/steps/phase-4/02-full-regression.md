# Phase 4 / 02 — Full regression on a fresh machine

**Goal:** every scenario and twin behaves as it must on a container built only by `scripts/setup.sh engines`.

**Known (2026-12-22, 4 cores, JOBS=3):** accel, arduino_basics and arduino_bme280 passed on every board (16 pairs) in
12 minutes, most of it firmware builds; 76 examples and spikes in all, so a full run takes hours. Run it in the
background, in groups of names, and note each group's result here.

**To do**
- `JOBS=3 bash scripts/scenarios.sh`; the full list is in /tmp/simora-scenarios.log.
- Fix each failure at its cause (package version, engine, model or scenario) or split a bigger one into its own step.
- Then the rest of `checks/ci.sh`: `spikes/cellular/check.sh`, `spikes/renode-stm32/run.sh`, `gdb_slices.py`,
  `hwcheck_sim.py`, `web_page.py` (needs Python playwright: say in setup.sh how, keep it optional).
- Pin the PlatformIO platform versions that passed, if a moving version caused a failure.

**Done when:** scenarios.sh reports 0 failed; the numbers and the wall time are in the handoff note.

**Out of scope:** new scenarios; the F411RE GPS bug (03).
