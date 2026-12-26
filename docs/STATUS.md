# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-27/01-features-together](steps/phase-27/01-features-together.md)
**Report counter:** 0/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-26-phase-26-phase-end.md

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
| 23 | How fast: CPU speed and bus clocks | done |
| 24 | Updates and flash life | done |
| 25 | A whole firmware with real signals | done |
| 26 | Signals, updates and flash life for the workbench | done |
| 27 | Everything at once, projects that keep their inputs | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 27 — Everything at once, projects that keep their inputs

| Step | State | Commit |
| --- | --- | --- |
| [01-features-together](steps/phase-27/01-features-together.md) | pending |  |
| [02-saved-inputs](steps/phase-27/02-saved-inputs.md) | pending |  |
| [03-network-apps-speed](steps/phase-27/03-network-apps-speed.md) | pending |  |
| [04-gate](steps/phase-27/04-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 26).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 49 device models, 48 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 66 evaluation tasks (docs/evals/README.md).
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

### phase-26/05 — done (2d6dfde)
- Full run 51919901682 on 6d2f581: every job green, 844 of 844 pairs. docs/features.md, parts.md and pins.md from the run: unchanged.
- Report: docs/reports/2026-12-26-phase-26-phase-end.md. Phase 26: docs/history/phase-26.md. Phase 27: docs/steps/phase-27 (T-044).
- Next step will use: checks/feature_matrix.py `FEATURES`, `attempt(...)`.

### phase-26/04 — done (769a18d)
- Nine tasks in simora/evals; checks `follow`, `power`, `flash`, `offer`, `update` (simora/evals.py `Check.step`). Round 27: 5 of 6, after the fixes 3 of 3 on fresh tasks.
- Fixed: the prompt (vr::AnalogStream, vr::Settings, vr::Every in tasks), `driver_api` gives Verino's headers, tool answers have `outputs` and `chip_setup`.
- Verino 7b7d7e0: the simulator's Ethernet took GPIO5 (SCL of the ESP32-C3). Scenario spikes/i2c-env/sim/scenario-esp32c3-net.yaml.
- Run: `python3 -m simora eval --selftest --tasks two-cores,update-goes-back`

### phase-26/03 — done (f20d701)
- simora/liveupdate.py `LiveSession.offer_update(image, path, interrupt)`; `Bench.offer_update(files, parts, path, interrupt)` builds while the session runs; messages
  `offer_update` and `update`, assistant tool `offer_update`, page: Update in the Network panel; example ota_update; build environments `<board>_ota` (buildbase).
- ESP32, S3, C3: power cut, server stops, damaged byte, a version that never confirms: each from the page, twin included. The bootloader and the flash say what runs.
- QEMU patch 0024: the interrupt matrix of the ESP32 and S3; before it a software restart could crash an ESP32 app for good.
- Run: `python3 checks/web_page.py update_c3 update_s3`; `python3 checks/example_try.py --examples ota_update`
- Open: full run 51858587770: 842 of 843 pairs, the rest green; the one, gpio-sonar on the S3, also fails without the patch and has `icount: 3` now; ESP32 apps with a network run at a third of real time.
