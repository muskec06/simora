# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-17/04-gate](steps/phase-17/04-gate.md)
**Report counter:** 2/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-24-phase-15-16-phase-end.md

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
| 17 | One command against every failure | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 17 — One command against every failure

| Step | State | Commit |
| --- | --- | --- |
| [01-stress](steps/phase-17/01-stress.md) | done | 5459217 |
| [02-workbench](steps/phase-17/02-workbench.md) | done | 2f5dfc9 |
| [03a-examples](steps/phase-17/03a-examples.md) | done | 0249e11 |
| [03b-network](steps/phase-17/03b-network.md) | done | 357f8af |
| [03c-drivers](steps/phase-17/03c-drivers.md) | done | d3047f3 |
| [04-gate](steps/phase-17/04-gate.md) | active |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16).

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

### phase-17/03c-drivers — done (d3047f3)
- What exists: spikes/driver-faults scenario pair `-late` (every part missing at power-up), column "Late" in docs/driver-faults.md: 31 of 31 by themselves.
- verino-drivers fddce54: `restore()` in the five port expanders, every channel of the PCA9685 again; a call that returns false is kept, not lost.
- Bug found: checks/driver_faults.py read the log of an older run by hand; it now reads the one scripts/scenarios.sh leaves (`OUT`).
- Full run 51640309812 found: a power cut never worked on the F103 (two of Simora's units at one address), fixed with a pair in
  spikes/power-cut and a test; a check that breaks now says so in place of waiting.
- Next step will use: a full Actions run. Run: `python3 checks/driver_faults.py`

### phase-17/03a-examples and 03b-network — done (357f8af)
- What exists: checks/example_stress.py → docs/example-faults.md, also in the job "first-use (stress)"; stress counts the device's MQTT messages and its
  web server's answers (`_ask`) and sees a restart by `engine.resets()` (Renode) or the ROM's first line (ESP32).
- Verino b703553 (docs/changes/0030): a W5500 that lost its cable, wires or power comes back; its examples and ours no longer stop at power-up.
- Bug found in the C6 adapter: a chip select whose driver was removed and installed again was taken for a GPIO (`CS_LET_GO`, `NO_CS_LINE`).
- Next step will use: a full Actions run. Run: `python3 checks/example_stress.py --examples w5500_mqtt`
- Decision: T-034.

### phase-17/02-workbench — done (2f5dfc9)
- What exists: simora/livepower.py (`LivePower.cut_power()`, `world(key, how, *args)`, `stress(window)`), buttons "power" and "Try failures" (session.js
  `showStress`), tools `power_cycle` and `try_failures`, evaluation check `stress: pass` and task robust-station; stress also leaves each part out at power-up.
- Rule: an input from outside the board goes to the engine through `world()`, else a power cut loses it.
- Next step will use: `python3 -m simora stress`; the thermostat example and others stopped for good (`fatal`) when a part was missing at power-up: fixed in 03a.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium usability`; 03a: `python3 checks/example_stress.py` → docs/example-faults.md
