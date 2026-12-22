# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-6/02-c6-engine](steps/phase-6/02-c6-engine.md) (asks the owner first); phase-5/03 as soon as a board is there
**Report counter:** 3/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-22-phase-4-phase-end.md

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 | Spike: engines chosen | done |
| 1 | Core: formats, runner, report | done |
| 2 | Engines, buses, services | done |
| 3 | Workbench, assistant, modem | done; the rest is under "Waiting" |
| 4 | Consolidation | done |
| 5 | Hardware parity | 03 waits for boards |
| 6 | MCU and driver range | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

## Phase 6 — MCU and driver range

| Step | State | Commit |
| --- | --- | --- |
| [01-driver-matrix](steps/phase-6/01-driver-matrix.md) | done | 2d697a4 |
| [02-c6-engine](steps/phase-6/02-c6-engine.md) | pending | asks the owner |
| [03-esp32c6](steps/phase-6/03-esp32c6.md) | pending | |
| [04-new-drivers](steps/phase-6/04-new-drivers.md) | pending | |
| [05-nrf52840](steps/phase-6/05-nrf52840.md) | pending | |
| [06-stm32-more](steps/phase-6/06-stm32-more.md) | pending | |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3) and Renode (STM32 F1/F4/F7/G0/L1/L4, i.MX RT1064) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 40 device models, 39 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 45 evaluation tasks (docs/evals/README.md).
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

### phase-6/01-driver-matrix — done (2d697a4)
- What exists: checks/driver_evidence.py (`record-all [spike]`, `matrix`, `family()`), checks/driver_gaps.yaml (reasons),
  "also" boards in spikes/*/sim/run.json; 38 drivers on Xtensa, RISC-V, F4 and two more STM32 families, but ws2812
- Engine faults found: F103 pins ignored open drain (PinParts.cs `WatchMode`); the S3's cores stayed at 40 MHz, so
  busy-waits ran four times long (qemu-patches/0010; docs/upstream/espressif-qemu-s3-cpu-clock.md)
- Workbench: without an I2C part a small chip's I2C pins are free (a keypad fits the ESP32-C3)
- Run: `python3 checks/driver_evidence.py matrix`; next step will use: simora/engines/qemu.py, qemu-build.sh
- 366 of 366 pairs passed in Actions at c14abb4. Open: ws2812 has no STM32 backend (candidate for 6/04)

### phase-5/02-parity-kit — done (96ef452)
- What exists: parity/ (app, parts.yaml with tolerances and sources, one folder per board), checks/parity.py
  (`run`, `compare`, `dry`, `wiring`; `parse()`, `compare()`, `judge()`); no board has been involved
- Dry run on the three boards: 27 quantities equal; both twins report exactly their own fault
- Run: `python3 checks/parity.py dry [board]`; at a board: parity/README.md
- Fixed on the way: `simora run --out <relative>` with single-wire parts on Renode; a race in `run_logged`'s time limit
- Open: Verino keeps 8 I2C addresses per bus on the ESP32, later ones fail as Invalid; a Renode board without
  `timer_hz` runs its timers at 10 MHz without a word; the pin solver offers BlackPill PB2 (BOOT1) for pull-up parts

### phase-5/01-workbench-rest — done (7095c01)
- What exists: build.py `run_logged(cmd, cwd, timeout, progress)`, page message `build`/`progress` (step, compiled, first);
  devices.js `hold(b, down, up)` (pointer, Space, Enter); evals.js `evalButton`; the wiring drawing fits or scrolls
- checks/web_page.py: `usability` holds every point, the page before fails them; 5 of 5 cases pass
- Next step will use: checks/hwcheck_sim.py, spikes/*/hwcheck.yaml, Verino's tools/hwcheck.py, `simora bom`
- Open: with six or more parts the fitted wiring drawing is small; "Actual size" is the way to read it
