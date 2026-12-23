# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-6/04d-motor-driver](steps/phase-6/04d-motor-driver.md); phase-5/03 as soon as a board is there
**Report counter:** 2/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-23-phase-6-interim-2.md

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
| [02-c6-engine](steps/phase-6/02-c6-engine.md) | done | b2178bc |
| [03a-esp32c6-engine](steps/phase-6/03a-esp32c6-engine.md) (03 split) | done | 582ee05 |
| [03b-esp32c6-pins](steps/phase-6/03b-esp32c6-pins.md) | done | 767c45a |
| [03c-esp32c6-workbench](steps/phase-6/03c-esp32c6-workbench.md) | done | 2379be3 |
| [04a-i2c-memory](steps/phase-6/04a-i2c-memory.md) (04 split) | done | 79f0af3 |
| [04b-rfid](steps/phase-6/04b-rfid.md) | done | 3635f16 |
| [04c-touch](steps/phase-6/04c-touch.md) | done | 5f0d369 |
| [04d-motor-driver](steps/phase-6/04d-motor-driver.md) | pending | |
| [05-nrf52840](steps/phase-6/05-nrf52840.md) | pending | |
| [06-stm32-more](steps/phase-6/06-stm32-more.md) | pending | |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 F1/F4/F7/G0/L1/L4, i.MX RT1064) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 44 device models, 43 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 49 evaluation tasks (docs/evals/README.md).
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

### phase-6/04c-touch — done (5f0d369)
- What exists: verino-drivers `xpt2046` (`Xpt2046::read()`, `Calibration::from`; branch only, eefb3d4), models/xpt2046.py,
  `type: point` inputs, page `bindPen`/`syncPen` (state.js), D/C pin of colour displays in the workbench (`_dc`,
  appparts.py), task check `pixel`, spikes/touch (7 boards), task touch-lamp
- Next step will use: spikes/touch as the pattern; simora/motors.py for a motor behind a driver chip
- Run: `bash scripts/scenarios.sh touch`
- Decision: the pen is given in percent of the screen, so it fits any display; the panel's plate values are assumed
- Open: Simora's main waits for the drivers' merge, as for 04b

### phase-6/04b-rfid — done (3635f16)
- What exists: verino-drivers `mfrc522` (`Mfrc522::read(Find)`, `result()`; branch only, 0c6549c), models/mfrc522.py
  (`Card`), text inputs (`model.input_value`, `type: uid`), page control `cardRow`, spikes/rfid (7 boards), task card-access
- Next step will use: models/mfrc522.yaml and spikes/rfid as the pattern; `lines:` of a model for an interrupt pin
- Run: `bash scripts/scenarios.sh rfid`
- Decision: two cards at once are reported, not sorted out; a UID in YAML must be quoted (`simora check` says so)
- Open: this commit needs verino-drivers with mfrc522 (buildbase links it), so Simora's main waits for the owner's word on
  the drivers' merge; a BlackPill session that polls the reader every 20 ms runs at about half of real time

### phase-6/03c-esp32c6-workbench — done (2379be3)
- What exists: workbench board `esp32c6` (web/templates/esp32c6.cpp), appsession.py (`check_engine`, `session_pads`,
  `_solved_bus_pins`), pins.c modes K, A, T (`arm_keypad|arm_amux|arm_tm1637`), W5500 on the C6 (espemu.py `CS_STANDS`)
- Tasks aquarium-heater and door-code; driver matrix has a C6 column: 37 of 39 drivers, HX711 and 74HC165 refused
- Next step will use: `RegisterDevice.spi_exchange`, spikes/spi as the pattern; record the C6 with `driver_evidence.py`
- Run: `python3 checks/hwcheck_sim.py keypad tm1637 amux`
- Open: the C6 evidence in verino-drivers is on its branch, its main needs the owner's word; Verino's examples have no C6
  env (push to verino needs it too); motor and stepper spikes lock GPIO6, which is I2C on the C6; W5500 on the C6 has no scenario pair
