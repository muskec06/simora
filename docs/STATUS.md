# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-6/05b-nrf52840-models](steps/phase-6/05b-nrf52840-models.md); phase-5/03 as soon as a board is there
**Report counter:** 0/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-23-phase-6-interim-3.md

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
| [04d-motor-driver](steps/phase-6/04d-motor-driver.md) | done | dfe4b60 |
| [05a-nrf52840-gaps](steps/phase-6/05a-nrf52840-gaps.md) (05 split) | done | f88a96f |
| [05b-nrf52840-models](steps/phase-6/05b-nrf52840-models.md) | pending | |
| [05c-nrf52840-backend](steps/phase-6/05c-nrf52840-backend.md) | pending | needs a push to verino |
| [05d-nrf52840-analog](steps/phase-6/05d-nrf52840-analog.md) | pending | |
| [06-stm32-more](steps/phase-6/06-stm32-more.md) | pending | |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 F1/F4/F7/G0/L1/L4, i.MX RT1064) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 45 device models, 44 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 50 evaluation tasks (docs/evals/README.md).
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

### phase-6/05a-nrf52840-gaps — done (f88a96f)
- What exists: docs/nrf52840.md (works, missing, sizes), spikes/nrf52840 (build.sh, main.c, scenario pair), pins `P0.13`
  (pins.py), nrf52840.repl in `platform_copy` (renode.py)
- Next step will use: `platform_copy` to put Simora's models in; simora/engines/ImxrtLpi2c.cs as the pattern for TWIM
- Run: `sh spikes/nrf52840/build.sh && python3 -m simora run spikes/nrf52840/scenario.yaml`
- Decision: T-024 (units with DMA)
- Open: UART reception and PPI not measured; the spike is not in scripts/scenarios.sh (no PlatformIO project)

### phase-6/04d-motor-driver — done (dfe4b60)
- What exists: verino-drivers `drv8830` (`drive_mv`, `faults()`; d1fbe85), models/drv8830.py (`motor_state()`: rpm, mode, amps,
  fault), scenario check `expect: {motor: …}` (runexpect.py), `_chip_motors` (live.py), page `chipMotors`, spikes/i2c-motor
  (7 boards), task belt-jam
- Next step will use: spikes/i2c-motor/platformio.ini as the pattern for one more board env
- Run: `bash scripts/scenarios.sh i2c-motor`
- Decision: a chip that drives a motor owns the motor (`motor_state()` of its model); motor values are assumed
- Open: TMC2209 not done; the drivers' CI still starts no jobs

### phase-6/04c-touch — done (5f0d369)
- What exists: verino-drivers `xpt2046` (`Xpt2046::read()`, `Calibration::from`; eefb3d4), models/xpt2046.py,
  `type: point` inputs, page `bindPen`/`syncPen` (state.js), D/C pin of colour displays in the workbench (`_dc`,
  appparts.py), task check `pixel`, spikes/touch (7 boards), task touch-lamp
- Next step will use: spikes/touch as the pattern; simora/motors.py for a motor behind a driver chip
- Run: `bash scripts/scenarios.sh touch`
- Decision: the pen is given in percent of the screen, so it fits any display; the panel's plate values are assumed
- Open: the CI of verino-drivers starts no jobs (since 2026-12-05 at least): its checks run only by hand
