# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-15/03-gate](steps/phase-15/03-gate.md) and [phase-16/05-gate](steps/phase-16/05-gate.md): full run 51613228584. Then [phase-17/03-examples](steps/phase-17/03-examples.md)
**Report counter:** 8/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-24-phase-14-phase-end.md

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
| 9 | First use of the workbench | done |
| 10 | Every pin and part of every board | done |
| 11 | Every Verino feature on every board | done |
| 12 | The rest of Verino on every board | done |
| 13 | STM32H743 | done |
| 14 | FreeRTOS on every board | done |
| 15 | Time to the first run in the workbench | gate running |
| 16 | Parts that fail | gate running |
| 17 | One command against every failure | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 15 — Time to the first run

| Step | State | Commit |
| --- | --- | --- |
| [01-measure](steps/phase-15/01-measure.md) | done | 1618ff7 |
| [02-cut](steps/phase-15/02-cut.md) | done | 1618ff7 |
| [03-gate](steps/phase-15/03-gate.md) | pending |  |

## Phase 16 — Parts that fail

| Step | State | Commit |
| --- | --- | --- |
| [01-faults](steps/phase-16/01-faults.md) | done | 7b168dc |
| [02-workbench](steps/phase-16/02-workbench.md) | done | 7b168dc |
| [03-drivers](steps/phase-16/03-drivers.md) | done | 4721c0f |
| [04-power-cut](steps/phase-16/04-power-cut.md) | done | 4721c0f |
| [05-gate](steps/phase-16/05-gate.md) | pending |  |

## Phase 17 — One command against every failure

| Step | State | Commit |
| --- | --- | --- |
| [01-stress](steps/phase-17/01-stress.md) | done | 5459217 |
| [02-workbench](steps/phase-17/02-workbench.md) | done | 2f5dfc9 |
| [03-examples](steps/phase-17/03-examples.md) | pending |  |
| [04-gate](steps/phase-17/04-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 45 device models, 44 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 52 evaluation tasks (docs/evals/README.md).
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

### phase-17/02-workbench — done (2f5dfc9)
- What exists: simora/livepower.py (`LivePower.cut_power()`, `world(key, how, *args)`, `stress(window)`), buttons "power" and "Try failures" (session.js
  `showStress`), tools `power_cycle` and `try_failures`, evaluation check `stress: pass` and task robust-station; stress also leaves each part out at power-up.
- Rule: an input from outside the board goes to the engine through `world()`, else a power cut loses it.
- Next step will use: `python3 -m simora stress`; the thermostat example and others stop for good (`fatal`) when a part is missing at power-up.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium usability`

### phase-17/01-stress — done (5459217)
- What exists: `simora stress <scenario>` (simora/stress.py `Stress.all()`, `text(res)`; docs/stress.md), spikes/stress (five kinds of app),
  checks/stress_kinds.py and its job "first-use (stress)".
- Checked: every kind of app named rightly on the C3, C6, BlackPill and nRF52840.
- Next step will use: `Stress(run, window, say)` needs a `Run` that has reached its normal work; `run.power_cycle()` for the button.
- Run: `python3 -m simora stress spikes/stress/sim/scenario-esp32c3.yaml`

### phase-16/03-drivers and 04-power-cut — done (4721c0f)
- What exists: checks/driver_faults.py → docs/driver-faults.md (31 drivers in one firmware, spikes/driver-faults); step `power: cycle`
  (`Run.power_cycle()`, `engine.cut_power(path)`, `kept=`); spikes/power-cut on 8 boards and all three engines, each with its twin.
- verino-drivers ecfd947: no value before the first sample, set up again after an error; before, six of 31 gave made-up values in the run.
- Models corrected: LIS3DH, LIS2DW12 (power-down), SCD4x (NACK without data), 24LC256 (interrupted write), parts keep state when only the chip restarts.
- Next step will use: a full Actions run with verino-drivers main. Run: `python3 checks/driver_faults.py`
