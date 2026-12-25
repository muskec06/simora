# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-23/05-gate](steps/phase-23/05-gate.md)
**Report counter:** 0/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-25-phase-22-phase-end.md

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
| 22 | Radio and the SPI clock mode | done |
| 23 | How fast: CPU speed and bus clocks | active |
| 24 | Updates and flash life | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 23 — How fast: CPU speed and bus clocks

| Step | State | Commit |
| --- | --- | --- |
| [01-cpu-speed](steps/phase-23/01-cpu-speed.md) | done | eea9458 |
| [02-spi-clock-rate](steps/phase-23/02-spi-clock-rate.md) | done | eea9458 |
| [03-i2c-clock-rate](steps/phase-23/03-i2c-clock-rate.md) | done | eea9458 |
| [04-wifi-and-ble-together](steps/phase-23/04-wifi-and-ble-together.md) | done | 1141c75 |
| [05-gate](steps/phase-23/05-gate.md) | pending |  |

## Phase 24 — Updates and flash life

| Step | State | Commit |
| --- | --- | --- |
| [01-flash-wear](steps/phase-24/01-flash-wear.md) | done | d540c6f |
| [02-interrupted-update](steps/phase-24/02-interrupted-update.md) | pending |  |
| [03-update-in-stress](steps/phase-24/03-update-in-stress.md) | pending |  |
| [04-gate](steps/phase-24/04-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 22).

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

### phase-24/01 — done (d540c6f)
- simora/flashwear.py (`FlashWear.poll/summary/note`): sector erases from renode.log and qemu.log; life = data sheet cycles x time between erases. Report `flash_wear`,
  scenario key `flash_years` (fails the run), hint, workbench note, JUnit case. Simora's flash units log each erase; FlashTell.cs for Renode's F4 and H7 units.
- spikes/flash-wear on 12 boards: expected life from the layout of Verino's store and of NVS; the twin asks for more.
- Found: `vr::Settings` (STM32, nRF52, RT1064) erased every area twice in a round. Fixed in Verino: twice the life, half the pause.
- Next step will use: `power` steps and services http with Verino's examples/ota. Run: `bash scripts/scenarios.sh flash-wear`

### phase-23/04 — done (1141c75)
- spikes/ble-setup (ESP32-C6, C3, S3 on esp-emulator): name and password over Bluetooth LE, first a wrong one, then online and MQTT; twin with only the wrong one.
- Workbench: vr::ble and vr::net in one app on every ESP32 board (`sdkconfig.net` in the `_ble` builds; the image always fitted). The assistant's tool `phone`
  (connect, write, disconnect), checks `phone` and `phone_seen` (simora/evals.py), task `setup-by-phone` with its broken twin.
- On QEMU the network takes any password: such an app needs the C5 or C6 (docs/network.md).
- Verino ae1e233, 7b1965f: `vr::net::begin(Wifi)` again joins another network. New rows for the gate: `BLE with a network`, `lora-sensor`.
- Run: `python3 -m simora eval --selftest --tasks setup-by-phone`

### phase-23/01, 02 and 03 — done (eea9458)
- 01: `cpu_mips` (simora/stm32gen.py), `board: {mips: n}`: STM32C0 45, G0 60, F103 90, nRF52840 80, the rest 100; measured with a counted loop.
- 02: engines tell the SPI rate ("M <mode> <Hz>", QEMU patch 0019, `spi_rate`), models have `max_hz`; too fast: every bit late. spikes/spi-mode `*-rate`.
- 03: the I2C rate goes with the address ("S <Hz>", patch 0020, `i2c_rate`); too fast: no acknowledge. spikes/i2c-clock on 11 boards.
- `Run.clock_notes()`: hint, workbench events (`note`), the assistant's `clock_notes`; report `spi_clock`, `i2c_clock`.
- Verino b2f6369 `vr::I2c::limit` (0033); verino-drivers f212af4: PCF8574, LCD and SCD4x at 100 kHz. Run: `bash scripts/scenarios.sh i2c-clock spi-mode`
