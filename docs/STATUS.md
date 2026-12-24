# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-9/04-starting-points](steps/phase-9/04-starting-points.md)
**Report counter:** 3/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-23-phase-8-phase-end.md

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 | Spike: engines chosen | done |
| 1 | Core: formats, runner, report | done |
| 2 | Engines, buses, services | done |
| 3 | Workbench, assistant, modem | done; the rest is under "Waiting" |
| 4 | Consolidation | done |
| 5 | Hardware parity | 03 waits for boards |
| 6 | MCU and driver range | done |
| 8 | Strict chip setup, loose ends | done |
| 9 | First use of the workbench | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 9 — First use of the workbench

| Step | State | Commit |
| --- | --- | --- |
| [01-first-run-in-seconds](steps/phase-9/01-first-run-in-seconds.md) | done | 72fd9b4 |
| [02-see-the-result](steps/phase-9/02-see-the-result.md) | done | f6e3f7a |
| [03-what-to-do-next](steps/phase-9/03-what-to-do-next.md) | done | 0aebece |
| [04-starting-points](steps/phase-9/04-starting-points.md) | pending | |
| [05-gate](steps/phase-9/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Phase 6 and 8 steps: docs/history/phase-6.md, docs/history/phase-8.md.

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 C0/F1/F4/F7/G0/G4/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 45 device models, 44 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 51 evaluation tasks (docs/evals/README.md).
- Parity kit for a first board run: parity/README.md, checks/parity.py (dry run only so far).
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

### phase-9/03-what-to-do-next — done (0aebece)
- What exists: simora/appexamples.py (`EXAMPLE_LIST` with `try`, `starter_try()`), page bench.js (`showTry()`, `doTry()`, `hintsOf()` by the app's first line)
- Next step will use: `EXAMPLE_LIST` fields `group` and `about` (not on the page yet)
- Run: `python3 checks/web_page.py hints` (HINTS="esp32c3 blackpill" picks projects)
- Decision: a hint is the page's own messages plus the proof it worked; a text no run has shown does not go in
- Open: expander cards still show their input bytes as sliders

### phase-9/02-see-the-result — done (f6e3f7a)
- What exists: bench.css (`.instruments` in columns, the stage over dock and serial), `partsPlan()` in devices.js, board preview in board.js.
- Found on the way: two `simora app` on one computer used the same `bench-<n>` folder; now `bench-<pid>-<n>`, and build.py keeps a
  firmware only if its sources did not change meanwhile.
- Next step will use: the example list in appboards.py and `partsPlan()` for the hints.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium first usability`
- Open: an expander's card shows its input bytes as sliders ("Gpa 255 mask"): no use to a person.

### phase-9/01-first-run-in-seconds — done (72fd9b4)
- What exists: build.py keeps firmware under its sources and `library_key()` (`~/.cache/simora/builds/firmware`, 1 GB at most), `warm()`,
  `simora warm`, `simora app --no-warm`; `prepare()` in bench.py: files and build environment of a page's project.
- Measured on the ESP32-C3 starter: 97 s first, 65 s after a reload; now 1 to 2 s when prepared.
- Next step will use: `checks/web_page.py` (case `first` as the pattern).
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium first`
- Decision: phase 9 is the first use of the workbench (T-026).
- Open: a board nobody prepared still takes about 100 s once; the page says so only in small print (step 03).
