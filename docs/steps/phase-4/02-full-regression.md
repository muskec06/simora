# Phase 4 / 02 — Full regression on a fresh machine

**Goal:** every scenario and twin behaves as it must on a container built only by `scripts/setup.sh engines`.

**To do**
- `JOBS=3 bash scripts/scenarios.sh`; list of failures in /tmp/simora-scenarios.log. The first run's result is in the
  handoff note of the restructure step (docs/STATUS.md).
- Fix each failure at its cause (package version, engine, model or scenario) or split a bigger one into its own step.
- Then the rest of `checks/ci.sh`: `spikes/cellular/check.sh`, `spikes/renode-stm32/run.sh`, `gdb_slices.py`,
  `hwcheck_sim.py`, `web_page.py` (needs Python playwright: say in setup.sh how, keep it optional).
- Pin the PlatformIO platform versions that passed, if a moving version caused a failure.

**Done when:** scenarios.sh reports 0 failed; the numbers and the wall time are in the handoff note.

**Out of scope:** new scenarios; the F411RE GPS bug (03).
