# Phase 4 — older handoff notes

### phase-4/00-restructure — done (da88ceb)
- What exists: scripts/{setup,check,scenarios,env}.sh, scripts/{map,progress}.py, LICENSE, NOTICE.md, docs/steps/phase-4/
- Next step will use: checks/driver_evidence.py, ../verino-drivers/drivers/*/library.json (`verino.sim[]`)
- Run: `bash scripts/check.sh`
- Decision: T-015 (proprietary licence), T-018 (layout), T-019 (CI)
- Open: found on the fresh machine: PlatformIO now ships esptool 5 as `tool-esptool`, so no ESP32 scenario started
  (fixed, tests/test_esptool.py). i2c-env ran on 8 boards; a full regression was started, see 02

### phase-4/01-driver-evidence — done (4593076)
- What exists: checks/driver_evidence.py (`check`, `record`), checks/hwcheck_sim.py --record, spikes/expanders (MCP23008,
  PCA9555, MCP23S17; BlackPill and ESP32-C3), broken twins for the tm1637, keypad and shift165 checklists
- Next step will use: `JOBS=3 bash scripts/scenarios.sh <names>`, checks/ci.sh
- Run: `python3 checks/driver_evidence.py`
- Decision: a checklist with a failing twin counts as `sim` evidence; report.json `models` now lists model names
  (it listed part names, which is where the wrong evidence came from)
- Open: verino-drivers changes are on its branch claude/keen-archimedes-d0jabm, not on its main
