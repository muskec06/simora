# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-21/04-gate](steps/phase-21/04-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-25-phase-20-phase-end.md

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
| 18 | A stuck I2C bus | done |
| 19 | Long runs and cold starts | done |
| 20 | The same failures on the ESP32 family | done |
| 21 | Precise inputs, storage, battery, one more chip | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 21 — Precise inputs, storage, battery, one more chip

| Step | State | Commit |
| --- | --- | --- |
| [01-precision-inputs](steps/phase-21/01-precision-inputs.md) | done | c454ef5 |
| [02-flash-and-battery](steps/phase-21/02-flash-and-battery.md) | done | c454ef5 |
| [03-esp32c5](steps/phase-21/03-esp32c5.md) | done | 8be9758 |
| [04-gate](steps/phase-21/04-gate.md) | active |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 48 device models, 47 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 55 evaluation tasks (docs/evals/README.md).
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

### phase-21/03 and phase-20/04 — done (8be9758)
- 20/04: full run 51716412569 green at the first attempt, 696 pairs. 21/03: ESP32-C5 on esp-emulator (`GPIOS`, `ADC1` in simora/engines/espemu.py), board
  `esp32c5` in the workbench, spikes with twins, 35 drivers with their part failing.
- CAN on the C5 and C6 (`services.can` + `board: {buses: {can0: {tx, rx}}}`; `CanOut`, `_serve_can` in espemu.py); Verino's can example has both boards.
- Verino and verino-drivers 9.0.0 of PlatformIO's espressif32 for every ESP32 chip (their change note 0032): two versions on one machine break builds.
- Next step will use: a full Actions run; docs/parts.md, features.md and pins.md from its logs. Run: `python3 checks/task_matrix.py --boards esp32c5`

### phase-21/01 and 02 — done (c454ef5)
- What exists: models max31865, ads1220, max17048 (strict timing); w25q32 0.2.0 is busy for the data sheet's maximum times. Drivers of the same names (`w25q`)
  in verino-drivers 5909696, each with a native test and evidence on 13 boards.
- spikes/data-logger (all four, 13 boards, twins), spikes/driver-faults now 35 drivers on five boards, tasks freezer-log and battery-scale.
- `simora check` refuses a YAML key that is there twice (PyYAML keeps the last without a word).
- Next step will use: PlatformIO espressif32 9.0.0 (ESP32-C5), Verino 59a7961 (its pins and board).
- Run: `bash scripts/scenarios.sh data-logger driver-faults`

### phase-20/01, 02, 03 — done (753276a)
- 01: spikes/driver-faults on the ESP32, S3, C3 and C6 with twins; 31 drivers behave as on the BlackPill (docs/driver-faults.md). It found that Verino took
  only 8 I2C addresses on a bus of the ESP32 family (fixed, Verino's CHANGELOG).
- 02: `clock:` and `SIMORA_CLOCK` on the ESP32, S3 and C3 (QEMU patch 0015, `timer_start_ms` of simora/engines/qemu.py); also a restart sets millis() to 0.
- 03: random RAM there too (patch 0016). The C6 has neither (docs/limits.md): it would take a breakpoint through esp-emulator's GDB port.
- Checked across the turn: 98 of 106 pairs; the 8 are scenarios that count on the first `vr::Every` (5), one slow network run (passes alone), two builds.
- Next step will use: a full Actions run (the engines are built anew). Run: `bash scripts/scenarios.sh cold-start long-run driver-faults`
