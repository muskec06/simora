# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-12/04-gate](steps/phase-12/04-gate.md)
**Report counter:** 3/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-24-phase-11-phase-end.md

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
| 12 | The rest of Verino on every board | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 12 — The rest of Verino on every board

| Step | State | Commit |
| --- | --- | --- |
| [01-wider-feature-matrix](steps/phase-12/01-wider-feature-matrix.md) | done | 348cc0c |
| [02-can-fd-units](steps/phase-12/02-can-fd-units.md) | done | a029f54 |
| [03-sleep-f7-rt](steps/phase-12/03-sleep-f7-rt.md) | done | 6472b06 |
| [04-gate](steps/phase-12/04-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11).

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

### phase-12/03-sleep-f7-rt — done (6472b06)
- What exists: Stm32F4Pwr.cs with `f7: true` (CR2 and CSR2, wake-up polarity, over-drive), F767 and F446 in spikes/stm32-sleep.
- Found: STOP switches the F7's over-drive off; Verino now turns it back on before it chooses the PLL again.
- Decision: no `vr::sleep` on the i.MX RT1064: it runs from its own flash and clocks that STOP switches off, and no board can prove the way back.
- Run: `python3 checks/verino_examples.py --slim stm32-sleep`

### phase-12/02-can-fd-units — done (a029f54)
- What exists: Stm32Fdcan.cs (FDCAN of the G4, classic frames), `can1` to `can3` in stm32gen.py, spikes/can-filter, `--read` in feature_matrix.py.
- Next step will use: `python3 checks/feature_matrix.py --read LOG... --table docs/features.md`
- Run: `python3 checks/verino_examples.py --slim can-filter`

### phase-12/01-wider-feature-matrix — done (348cc0c)
- What exists: rows for CAN, Modbus and RTOS; `no_can(board)` and `_can_pins()` in appsession.py: CAN on every board whose chip has it, but the C6.
- Found: a PWM that stops in the last two periods of a slice ran on for the page's parts (3 of 100 stops); `_silent_pwms()` in livestate.py.
- What exists: example_try.py runs the MQTT, HTTP, web server, BLE, CAN and Modbus examples on all their boards, each with a twin.
- Decision: these stay out of the feature matrix; SD cards are not a workbench part, so no `verino_fs` row.
