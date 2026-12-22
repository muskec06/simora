# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-5/02-parity-kit](steps/phase-5/02-parity-kit.md)
**Report counter:** 1/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-22-phase-4-phase-end.md

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 | Spike: engines chosen | done |
| 1 | Core: formats, runner, report | done |
| 2 | Engines, buses, services | done |
| 3 | Workbench, assistant, modem | done; the rest is under "Waiting" |
| 4 | Consolidation | done |
| 5 | Hardware parity | active; 03 needs boards |
| 6 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | pending | |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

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

### phase-5/01-workbench-rest — done (7095c01)
- What exists: build.py `run_logged(cmd, cwd, timeout, progress)`, page message `build`/`progress` (step, compiled, first);
  devices.js `hold(b, down, up)` (pointer, Space, Enter); evals.js `evalButton`; the wiring drawing fits or scrolls
- checks/web_page.py: `usability` holds every point, the page before fails them; 5 of 5 cases pass
- Next step will use: checks/hwcheck_sim.py, spikes/*/hwcheck.yaml, Verino's tools/hwcheck.py, `simora bom`
- Open: with six or more parts the fitted wiring drawing is small; "Actual size" is the way to read it

### phase-4/02-full-regression and 06-phase4-gate — done (2b227ef)
- What exists: .github/workflows/ci.yml (scenario run in 8 parts), scripts/parts.py; builds take turns
  (`build()` in checks/verino_examples.py), a failed build is named and does not stop its example
- 327 of 327 pairs at bc3d6d7 in 41 minutes; the 74 pairs of the models changed later (52face0) passed here
- The rest of checks/ci.sh passed: modem, STM32 DMA, GDB, GPS, 22 board checklists; not run: the LabWired pairs
- Run: `gh api -X POST repos/<owner>/simora/actions/workflows/ci.yml/dispatches -f ref=main`
- Next step will use: checks/web_page.py (`usability`), checks/web_audit.js

### phase-4/05e-workbench-fixes — done (52face0)
- What exists: checks/web_page.py case `usability` with checks/web_audit.js (cut off, contrast, names); `DEFAULTS` of a
  model class (what `current_inputs()` reports until an input is set); bench.js `savedProject`, `replacing`, `errorLines`
- The new case failed on the old page on all six points; 5 of 5 page cases pass now
- Run: `python3 checks/web_page.py --chrome <chrome> usability`; SHOTS=<folder> saves a screenshot per width
- Open: the points under "Out of scope" in the step file, now phase-5/01
