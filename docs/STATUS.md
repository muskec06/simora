# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-18/04-gate](steps/phase-18/04-gate.md)
**Report counter:** 5/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-24-phase-17-phase-end.md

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
| 15 | Time to the first run in the workbench | done |
| 16 | Parts that fail | done |
| 17 | One command against every failure | done |
| 18 | A stuck I2C bus | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 18 — A stuck I2C bus

| Step | State | Commit |
| --- | --- | --- |
| [01a STM32](steps/phase-18/01-stuck-bus.md) | done | eeb9ed5 |
| [01b other boards](steps/phase-18/01b-other-boards.md) | done | eeb9ed5 |
| [02a Verino on STM32](steps/phase-18/02-recovery.md) | done | eeb9ed5 |
| [02b Verino on the other boards](steps/phase-18/02-recovery.md) | done | eeb9ed5 |
| [03-stress](steps/phase-18/03-stress.md) | done | eeb9ed5 |
| [04-gate](steps/phase-18/04-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 45 device models, 44 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 53 evaluation tasks (docs/evals/README.md).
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

### phase-18/03-stress — done (eeb9ed5)
- What exists: `Stress.hold(part, bus)`, one trial for each I2C bus on Renode boards; the part never lets go by itself, so only an app (or vr::I2c) that sends the
  clocks passes. "Wires: Holds bus" in the workbench (state.js `faultRow`), a second click holds it again; `checks/web_page.py … wires`.
- Measured: the BlackPill app of spikes/stress built with Verino before 0031 is "lost" in this trial, with 0031 "ok".
- Next step will use: a full Actions run (04-gate). Run: `python3 -m simora stress spikes/stress/sim/scenario-blackpill.yaml`

### phase-18/01-stuck-bus and 02-recovery (a and b) — done (eeb9ed5)
- What exists: `fault: {<part>: stuck}` on all ten boards of Renode: simora/engines/I2cHold.cs (`Hold`, `HoldPins`, `Release`), `BusHeld`/`StopSeen` in the I2C models,
  `Renode.hold_bus(bus, on)`, simora/faults.py `fail(run, part, mode)` (scenarios, live sessions and stress all go through it).
- Verino docs/changes/0031: vr::I2c sends up to nine clocks and a STOP and repeats the transfer; the application sees no error.
- Lesson: Renode's GPIO port reads an open-drain output back as written, whatever holds the line (docs/lessons.md).
- ESP32 family: refused with a message; ESP-IDF frees the bus itself (docs/limits.md).
- Next step will use: `fail(run, part, "stuck")` in simora/stress.py.
- Run: `bash scripts/scenarios.sh faults`

### phase-17/03c-drivers — done (d3047f3)
- What exists: spikes/driver-faults scenario pair `-late` (every part missing at power-up), column "Late" in docs/driver-faults.md: 31 of 31 by themselves.
- verino-drivers fddce54: `restore()` in the five port expanders, every channel of the PCA9685 again; a call that returns false is kept, not lost.
- Bug found: checks/driver_faults.py read the log of an older run by hand; it now reads the one scripts/scenarios.sh leaves (`OUT`).
- Full run 51640309812 found: a power cut never worked on the F103 (two of Simora's units at one address), fixed with a pair in
  spikes/power-cut and a test; a check that breaks now says so in place of waiting.
- Next step will use: a full Actions run. Run: `python3 checks/driver_faults.py`
