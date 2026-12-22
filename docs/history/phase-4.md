# Phase 4 — Consolidation (closed 2026-12-22)

| Step | State | Commit |
| --- | --- | --- |
| [00-restructure](../steps/phase-4/00-restructure.md) | done | 10d91a0, da88ceb |
| [01-driver-evidence](../steps/phase-4/01-driver-evidence.md) | done | 4593076 |
| [02-full-regression](../steps/phase-4/02-full-regression.md) | done | dd4fa4a, bc3d6d7, 2b227ef |
| [03-f411re-gps](../steps/phase-4/03-f411re-gps.md) | done | 660fdce |
| [04-haiku-eval](../steps/phase-4/04-haiku-eval.md) | done | eb012b3 |
| [05a-split-runner](../steps/phase-4/05a-split-runner.md) | done | 118c968 |
| [05b-split-app](../steps/phase-4/05b-split-app.md) | done | eb012b3 |
| [05c-split-live](../steps/phase-4/05c-split-live.md) | done | 9a1bb1f |
| [05d-split-page](../steps/phase-4/05d-split-page.md) | done | 18717e8 |
| [05e-workbench-fixes](../steps/phase-4/05e-workbench-fixes.md) | done | 52face0 |
| [06-phase4-gate](../steps/phase-4/06-phase4-gate.md) | done | this report |

Report: docs/reports/2026-12-22-phase-4-phase-end.md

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

### phase-4/05c-split-live and 05d-split-page — done (18717e8)
- What exists: live.py (`LiveSession`: loop, start, stop), liveinput.py (user actions), livestate.py (what changed),
  livesignal.py (edge decoding); simora/web/page/{css,js}/ joined into index.html by `serve.page()` (`@@include` lines)
- live: 52 definitions identical to before; page: byte-identical to the old file; checks/web_page.py passes
- Next step will use: scripts/scenarios.sh, docs/reports/TEMPLATE.md

### phase-4/04-haiku-eval and 05b-split-app — done (eb012b3)
- What exists: docs/evals/2026-12-22-r26.md (12/12); app.py (server), appboards.py, appparts.py (`resolve_parts`),
  appsession.py (`session_file`, `bus_pins`), bench.py (`Bench`); old names still import from simora.app
- 34 definitions identical to before; checks/web_page.py passes 4 cases
- Run: `python3 checks/web_page.py --chrome <chrome>` (pip install playwright; in cloud sessions Chrome is under
  /opt/pw-browsers/chromium-*/chrome-linux64/chrome)
- Decision: T-020, no OpenRouter from sessions

### phase-4/05e-workbench-fixes — done (52face0)
- What exists: checks/web_page.py case `usability` with checks/web_audit.js (cut off, contrast, names); `DEFAULTS` of a
  model class (what `current_inputs()` reports until an input is set); bench.js `savedProject`, `replacing`, `errorLines`
- The new case failed on the old page on all six points; 5 of 5 page cases pass now
- Run: `python3 checks/web_page.py --chrome <chrome> usability`; SHOTS=<folder> saves a screenshot per width
- Open: the points under "Out of scope" in the step file, now phase-5/01

### phase-4/02-full-regression and 06-phase4-gate — done (2b227ef)
- What exists: .github/workflows/ci.yml (scenario run in 8 parts), scripts/parts.py; builds take turns
  (`build()` in checks/verino_examples.py), a failed build is named and does not stop its example
- 327 of 327 pairs at bc3d6d7 in 41 minutes; the 74 pairs of the models changed later (52face0) passed here
- The rest of checks/ci.sh passed: modem, STM32 DMA, GDB, GPS, 22 board checklists; not run: the LabWired pairs
- Run: `gh api -X POST repos/<owner>/simora/actions/workflows/ci.yml/dispatches -f ref=main`
- Next step will use: checks/web_page.py (`usability`), checks/web_audit.js
