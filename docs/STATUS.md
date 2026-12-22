# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-4/02-full-regression](steps/phase-4/02-full-regression.md)
**Report counter:** 3/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** none in the new format (older ones: docs/history/reports-2026-12.md)

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 | Spike: engines chosen | done |
| 1 | Core: formats, runner, report | done |
| 2 | Engines, buses, services | done |
| 3 | Workbench, assistant, modem | done; the rest is under "Waiting" |
| 4 | Consolidation | active |
| 5 | Hardware parity | planned, needs boards |
| 6 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 4 — Consolidation

| Step | State | Commit |
| --- | --- | --- |
| [00-restructure](steps/phase-4/00-restructure.md) | done | 10d91a0, da88ceb |
| [01-driver-evidence](steps/phase-4/01-driver-evidence.md) | done | 4593076 |
| [02-full-regression](steps/phase-4/02-full-regression.md) | partial | running |
| [03-f411re-gps](steps/phase-4/03-f411re-gps.md) | done | 660fdce |
| [04-glm-eval](steps/phase-4/04-glm-eval.md) | pending | owner: go-ahead for up to 3 USD |
| [05a-split-runner](steps/phase-4/05a-split-runner.md) | done | 118c968 |
| [05b-split-app](steps/phase-4/05b-split-app.md) | pending | |
| [05c-split-live](steps/phase-4/05c-split-live.md) | pending | |
| [05d-split-page](steps/phase-4/05d-split-page.md) | pending | |
| [06-phase4-gate](steps/phase-4/06-phase4-gate.md) | pending | |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3) and Renode (STM32 F1/F4/F7/G0/L1/L4, i.MX RT1064) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 40 device models, 39 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 45 evaluation tasks (docs/evals/README.md).
- Known limits: docs/limits.md. Lessons per engine: docs/lessons.md (grep the headings).

## Waiting (not steps yet)

| Item | Waits for |
| --- | --- |
| S3-04c: the spikes' `hwcheck.yaml` lists on real boards; EC200U modem run (QIACT after pdpdeact) | owner: boards (Verino A-12) |
| S3-12b: SSL and GNSS of the EG91xN modem family | owner: Quectel's notes (keep them out of the repository) |
| QEMU bug reports in docs/upstream/ | owner files them |
| S2-04 prices, S3-06 accounts, S3-07 launch, T-007 name check | owner: publishing decision |
| Scenario job in GitHub Actions | owner: secret CROSS_REPO_TOKEN (T-019) |

## Tried and rejected (at most 5 lines)

- Free-running QEMU for live sessions: more CPU than stepped real time (history/phase-3.md, measurements).
- `icount: off` for speed: Simora's run control stops working.

## Handoff notes (last 3)

### phase-4/05a-split-runner — done (118c968)
- What exists: runner.py (Run: time, steps, report), runstart.py (board set-up), runexpect.py (expectations, hints),
  devicehttp.py (HTTP and WebSocket requests), runtext.py (`_describe`), runutil.py (`seconds`, `QUANTUM`)
- All 31 definitions identical to before (`ast.dump`); 14 runs (7 scenarios with twins, both engines) gave the same step results
- Next step will use: `python3 scripts/map.py simora/app.py`
- Also (02): verino_examples.py never built a twin's own firmware env, so the cellular ESP32 twins could not run; fixed

### phase-4/03-f411re-gps — done (660fdce)
- What exists: checks/gps_pace.py (in checks/ci.sh), tests of `uart_clock()`, board key `uart_hz` in the schema
- The scenario pair for the F411RE already existed in Verino and passes; the step file rested on older notes. Cause:
  Renode's 8 MHz UART clock default, not host time (lessons.md, "GPS service")
- Run: `. scripts/env.sh; python3 checks/gps_pace.py f411`

### phase-4/01-driver-evidence — done (4593076)
- What exists: checks/driver_evidence.py (`check`, `record`), checks/hwcheck_sim.py --record, spikes/expanders (MCP23008,
  PCA9555, MCP23S17; BlackPill and ESP32-C3), broken twins for the tm1637, keypad and shift165 checklists
- Next step will use: `JOBS=3 bash scripts/scenarios.sh <names>`, checks/ci.sh
- Run: `python3 checks/driver_evidence.py`
- Decision: a checklist with a failing twin counts as `sim` evidence; report.json `models` now lists model names
  (it listed part names, which is where the wrong evidence came from)
- Open: verino-drivers changes are on its branch claude/keen-archimedes-d0jabm, not on its main
