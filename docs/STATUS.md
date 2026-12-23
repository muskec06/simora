# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-6/06b-stm32c0](steps/phase-6/06b-stm32c0.md); phase-5/03 as soon as a board is there
**Report counter:** 1/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-23-phase-6-interim-4.md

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
| [05b-nrf52840-models](steps/phase-6/05b-nrf52840-models.md) | done | ff08cc9 |
| [05c-nrf52840-backend](steps/phase-6/05c-nrf52840-backend.md) | done | d833526 |
| [05d-nrf52840-analog](steps/phase-6/05d-nrf52840-analog.md) (05d split) | done | 53ef380 |
| [05e-nrf52840-workbench](steps/phase-6/05e-nrf52840-workbench.md) | done | 9db04b1 |
| [05f-nrf52840-drivers](steps/phase-6/05f-nrf52840-drivers.md) (05e split) | done | 8761eaf |
| [06a-stm32g4](steps/phase-6/06a-stm32g4.md) (06 split) | done | 968cc07 |
| [06b-stm32c0](steps/phase-6/06b-stm32c0.md) | pending | |
| [06c-imxrt1064-workbench](steps/phase-6/06c-imxrt1064-workbench.md) | pending | |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 F1/F4/F7/G0/G4/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 45 device models, 44 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 51 evaluation tasks (docs/evals/README.md).
- Parity kit for a first board run: parity/README.md, checks/parity.py (dry run only so far).
- Known limits: docs/limits.md. Lessons per engine: docs/lessons.md (grep the headings).

## Waiting (not steps yet)

| Item | Waits for |
| --- | --- |
| S3-04c: the spikes' `hwcheck.yaml` lists on real boards; EC200U modem run (QIACT after pdpdeact) | owner: boards (Verino A-12) |
| S3-12b: SSL and GNSS of the EG91xN modem family | owner: Quectel's notes (keep them out of the repository) |
| verino `claude/stm32g4` (06a: the `nucleo_g474re` environments need it) and `claude/nrf52840-wait` (05f) into its main | owner's word |
| QEMU bug reports in docs/upstream/ | owner files them |
| S2-04 prices, S3-06 accounts, S3-07 launch, T-007 name check | owner: publishing decision |

## Tried and rejected (at most 5 lines)

- Free-running QEMU for live sessions: more CPU than stepped real time (history/phase-3.md, measurements).
- `icount: off` for speed: Simora's run control stops working.

## Handoff notes (last 3)

### phase-6/06a-stm32g4 — done (968cc07)
- What exists: rules `g4` (stm32gen.py), `g4: true` on `SimoraStm32L4Rcc`, ADC layout `g4`, `G4_ADC` (renode.py), board `nucleo_g474re`;
  pairs i2c-air, spi-thermo, pwm-hz, settings-stress; Verino branch `claude/stm32g4` (36bd49a) with six example pairs
- Next step will use: `python -m simora.stm32gen --import STM32C071RB.json`, Verino commit 36bd49a as the pattern
- Run: `bash scripts/scenarios.sh i2c-air spi-thermo`
- Decision: step 06 split into 06a, 06b (C0) and 06c (RT1064 on the workbench)
- Open: a full scenario run on Actions uses Verino's main: merge `claude/stm32g4` first; no driver evidence on the G4 yet

### phase-6/05f-nrf52840-drivers — done (8761eaf)
- What exists: `nrf52840_dk` environments and pairs for 23 bus spikes; `driver_evidence.py record-all --board nrf52840`;
  evidence for 41 of 42 drivers (not ws2812: ESP32 only) on verino-drivers' main (`nordicnrf52` in their platforms)
- Next step will use: the same pattern (generate from the `l476` pairs) for a G4 and a C0 board
- Run: `bash scripts/scenarios.sh accel rfid`
- Open: the full scenario set runs on Actions (run 51334068469); verino's branch `claude/nrf52840-wait` makes I2C-heavy programs 2.8 times faster in Simora

### phase-6/05e-nrf52840-workbench — done (9db04b1)
- What exists: board `nrf52840_dk` (appboards.py), template, evals/fan-knob, `WatchNrf` (PinParts.cs), `Renode.driven`,
  `pwm_ended` (livesignal.py); on verino's main: tools/pins_nrf52.py, board data, W5500
- Next step will use: `checks/hwcheck_sim.py --board nrf52840_dk <example>`; the `l476` scenario pairs as the pattern
- Run: `python3 -m simora eval --selftest --tasks fan-knob`
- Decision: active-low LEDs show off until the firmware drives their pin, on every Renode board
