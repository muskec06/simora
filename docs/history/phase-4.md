# Phase 4 — older handoff notes

### phase-4/00-restructure — done (da88ceb)
- What exists: scripts/{setup,check,scenarios,env}.sh, scripts/{map,progress}.py, LICENSE, NOTICE.md, docs/steps/phase-4/
- Next step will use: checks/driver_evidence.py, ../verino-drivers/drivers/*/library.json (`verino.sim[]`)
- Run: `bash scripts/check.sh`
- Decision: T-015 (proprietary licence), T-018 (layout), T-019 (CI)
- Open: found on the fresh machine: PlatformIO now ships esptool 5 as `tool-esptool`, so no ESP32 scenario started
  (fixed, tests/test_esptool.py). i2c-env ran on 8 boards; a full regression was started, see 02
