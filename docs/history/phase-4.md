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

### phase-4/03-f411re-gps — done (660fdce)
- What exists: checks/gps_pace.py (in checks/ci.sh), tests of `uart_clock()`, board key `uart_hz` in the schema
- The scenario pair for the F411RE already existed in Verino and passes; the step file rested on older notes. Cause:
  Renode's 8 MHz UART clock default, not host time (lessons.md, "GPS service")
- Run: `. scripts/env.sh; python3 checks/gps_pace.py f411`

### phase-4/05a-split-runner — done (118c968)
- What exists: runner.py (Run: time, steps, report), runstart.py (board set-up), runexpect.py (expectations, hints),
  devicehttp.py (HTTP and WebSocket requests), runtext.py (`_describe`), runutil.py (`seconds`, `QUANTUM`)
- All 31 definitions identical to before (`ast.dump`); 14 runs (7 scenarios with twins, both engines) gave the same step results
- Next step will use: `python3 scripts/map.py simora/app.py`
- Also (02): verino_examples.py never built a twin's own firmware env, so the cellular ESP32 twins could not run; fixed
