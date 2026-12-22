# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-4/02-full-regression](steps/phase-4/02-full-regression.md)
**Report counter:** 5/4 (interim report due) finished steps (interim report at 4; phase report at phase end)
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
| [04-haiku-eval](steps/phase-4/04-haiku-eval.md) | done | eb012b3 |
| [05a-split-runner](steps/phase-4/05a-split-runner.md) | done | 118c968 |
| [05b-split-app](steps/phase-4/05b-split-app.md) | done | eb012b3 |
| [05c-split-live](steps/phase-4/05c-split-live.md) | done | 9a1bb1f |
| [05d-split-page](steps/phase-4/05d-split-page.md) | done | 18717e8 |
| [05e-workbench-fixes](steps/phase-4/05e-workbench-fixes.md) | partial | affected scenarios running |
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

## Tried and rejected (at most 5 lines)

- Free-running QEMU for live sessions: more CPU than stepped real time (history/phase-3.md, measurements).
- `icount: off` for speed: Simora's run control stops working.

## Handoff notes (last 3)

### phase-4/05e-workbench-fixes — partial
- What exists: checks/web_page.py case `usability` with checks/web_audit.js (cut off, contrast, names); `DEFAULTS` of a
  model class (what `current_inputs()` reports until an input is set); bench.js `savedProject`, `replacing`, `errorLines`
- The new case failed on the old page on all six points; 5 of 5 page cases pass now
- Run: `python3 checks/web_page.py --chrome <chrome> usability`; SHOTS=<folder> saves a screenshot per width
- Open: the points under "Out of scope" in the step file
- Left: scenarios of the changed models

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
