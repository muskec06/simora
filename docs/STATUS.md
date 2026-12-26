# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-27/04-gate](steps/phase-27/04-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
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
| [01-features-together](steps/phase-27/01-features-together.md) | done | f160bda |
| [02-saved-inputs](steps/phase-27/02-saved-inputs.md) | done | 797b7d3 |
| [03-network-apps-speed](steps/phase-27/03-network-apps-speed.md) | done | 039a3e3 |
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

### phase-27/03 — done (039a3e3)
- QEMU patch 0027: with a network an idle chip keeps the host's pace. ESP32 0.46, S3 0.58, C3 0.76 of real time before, 1.00 now (http_client in a session; docs/lessons.md,
  "The pace of an app with a network"). Two causes: late waits added up; a lost wake-up with two cores. Draft for QEMU: docs/upstream/qemu-icount-lost-idle-wait.md.
- checks/net_pace.py `pace(spec, out, realtime, slow_s)`: session, unpaced (the chip must not outrun the host) and a twin; runs in the full run's `page` job.
- Run: `python3 checks/net_pace.py --boards esp32c3`
- Open: the full run of step 04 decides about main (the patch changes every QEMU run with a network).

### phase-27/02 — done (797b7d3)
- simora/keptinputs.py: `LiveSession.restore(inputs)`, `on_keep(key, message)`, `scenario_board(board, inputs, recordings)`. The page keeps the last value or signal of
  each input with the project (message `keep`, docs/live-protocol.md); `build_run` and simora.json take them as `inputs`. Not kept: docs/limits.md.
- simora/projectzip.py: `sim/scenario.yaml` in the zip starts with the same inputs; recordings are CSV files beside it. None for apps with a radio or updates, or on the i.MX RT.
- The event log shows the chip setup note ("chip setup: i2c0: no pin carries SCL"), once each.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium inputs_c3 inputs_f411`

### phase-27/01 — done (f160bda)
- checks/feature_matrix.py: features `all together` (network, MQTT, I2C, SPI, ADC, PWM, settings, interrupt, timer, task) and `all with an ADC stream`: 24 of 24 boards,
  twins fail. They run in the full run's `features` jobs.
- QEMU patch 0025: the timer groups lost time when an alarm ran late; an ESP32 timer could stop for good (spikes/timer-late). 0026: with a network an idle chip slept past
  its next timer on a busy computer. Draft for Espressif: docs/upstream/espressif-qemu-timer-group-late.md.
- Verino a3bc643: with an ADC stream the application's task could stay at priority 20 (spikes/stream-lock).
- Run: `python3 checks/feature_matrix.py --features "all together" --boards esp32c3,blackpill`
- Full run 51929760153: every job green; on main.
