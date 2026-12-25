# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-22/05-gate](steps/phase-22/05-gate.md)
**Report counter:** 4/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-25-phase-21-phase-end.md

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
| 21 | Precise inputs, storage, battery, one more chip | done |
| 22 | Radio and the SPI clock mode | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 22 — Radio and the SPI clock mode

| Step | State | Commit |
| --- | --- | --- |
| [01-wifi-and-ble](steps/phase-22/01-wifi-and-ble.md) | done | acac50c |
| [02-real-radio-on-esp32-c3-s3](steps/phase-22/02-real-radio-on-esp32-c3-s3.md) | done | acac50c |
| [03-spi-mode](steps/phase-22/03-spi-mode.md) | done | acac50c |
| [04-lora](steps/phase-22/04-lora.md) | done | f6cb033 |
| [05-gate](steps/phase-22/05-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 21).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 49 device models, 48 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 56 evaluation tasks (docs/evals/README.md).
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

### phase-22/04 — done (f6cb033)
- What exists: `plan_line` (simora/model.py): a line changes at its time on every engine (" L <pin> <level>+<ns>", QEMU patch 0018, SocketSPI.cs, SocketI2C.cs, espemu.py).
- models/sx1262, simora/services/lora.py (`services.lora`, steps `send: {lora}`, `expect: {lora}`), docs/network.md "LoRa"; driver `sx1262` in verino-drivers a1df8d5.
- spikes/lora (15 boards with twins, plus an unplugged radio), workbench part with a packet field, task lora-sensor.
- Fixed: a part with two wired lines lost the second one's change (`_drive_lines`, tests/test_lines.py).
- checks/two_engines.py `--read LOG` goes on where an earlier run stopped. Run: `bash scripts/scenarios.sh lora`

### phase-22/01, 02, 03 and phase-21/04 — done (acac50c)
- 21/04: full run 51728187359, 724 of 725 pairs; the one failure (gpio-sonar, ESP32-S3) passed 196 of 196 here. checks/verino_examples.py prints what a failed step saw.
- 01, 02: the ESP32 family's own Wi-Fi and BLE on esp-emulator (`engine: esp-emu`, `wifi: {ssid, password}`, simora/engines/netns.py), docs/network.md; workbench
  on the C5 and C6. checks/two_engines.py: the same spikes on QEMU and esp-emulator, docs/two-engines.md.
- 03: engines tell the SPI mode (`M <0..3>`), models have `SPI_MODES`, a wrong mode makes every bit late (simora/bridge.py); QEMU patch 0017; spikes/spi-mode.
- Next step will use: the SX1262 data sheet (Semtech DS.SX1261-2), models/w5500.py as the pattern of a part with a service. Run: `bash scripts/scenarios.sh spi-mode`

### phase-21/03 and phase-20/04 — done (8be9758)
- 20/04: full run 51716412569 green at the first attempt, 696 pairs. 21/03: ESP32-C5 on esp-emulator (`GPIOS`, `ADC1` in simora/engines/espemu.py), board
  `esp32c5` in the workbench, spikes with twins, 35 drivers with their part failing.
- CAN on the C5 and C6 (`services.can` + `board: {buses: {can0: {tx, rx}}}`; `CanOut`, `_serve_can` in espemu.py); Verino's can example has both boards.
- Verino and verino-drivers 9.0.0 of PlatformIO's espressif32 for every ESP32 chip (their change note 0032): two versions on one machine break builds.
- Next step will use: a full Actions run; docs/parts.md, features.md and pins.md from its logs. Run: `python3 checks/task_matrix.py --boards esp32c5`
