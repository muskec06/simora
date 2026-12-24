# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-14/03-gate](steps/phase-14/03-gate.md); 13/05 waits for its Actions run (51569371622)
**Report counter:** 4/4 finished steps; the phase-end report of 13/05 covers it (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-24-phase-12-phase-end.md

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
| 13 | STM32H743 | gate running |
| 14 | FreeRTOS on every board | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 13 — STM32H743

| Step | State | Commit |
| --- | --- | --- |
| [01-h743-core](steps/phase-13/01-h743-core.md) | done | c45757a |
| [02-h743-buses](steps/phase-13/02-h743-buses.md) | done | c45757a |
| [03-h743-analog-and-rest](steps/phase-13/03-h743-analog-and-rest.md) | done | c45757a |
| [04-h743-workbench](steps/phase-13/04-h743-workbench.md) | done | c45757a |
| [05-gate](steps/phase-13/05-gate.md) | pending |  |

## Phase 14 — FreeRTOS on every board

| Step | State | Commit |
| --- | --- | --- |
| [01-rtos-stm32](steps/phase-14/01-rtos-stm32.md) | done | 6d2534f |
| [02-rtos-rest](steps/phase-14/02-rtos-rest.md) | done | c74f4a4 |
| [03-gate](steps/phase-14/03-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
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

### phase-14/02-rtos-rest — done (c74f4a4)
- What exists: Verino 4333227 (rtos_app.cpp shared by three backends; nRF52840 tick from TIMER4), `two_tasks` example on all 23 boards, the assistant's line on tasks.
- Found by the kernel's own checks: GPIO and timer interrupts of the RT1064 ran at priority 0 (Verino, fixed); Renode gives the nRF52840 8 priority bits, it has 3.
- Next step will use: `python3 checks/feature_matrix.py --read LOG... --table docs/features.md` with the logs of a full run.
- Run: `python3 checks/example_try.py --examples two_tasks --boards nrf52840_dk`

### phase-14/01-rtos-stm32 — done (6d2534f)
- What exists: Verino cd40aae (src/third_party/freertos, rtos_kernel.h, `uses_rtos()` in verino_pre.py), examples/rtos on 8 STM32 boards, spikes/rtos-load.
- Next step will use: `run_as_task()` and `BusLock` as in stm32cube.cpp; FreeRTOSConfig.h takes `VR_NVIC_PRIO_BITS` (3 on the nRF52840).
- Found: feature_matrix.py took a build that failed without a compiler error for a refusal; it is a failure now and shows the log.
- Run: `bash $PWD/scripts/scenarios.sh rtos-load rtos`

### phase-13/03-h743-analog-and-rest and 04-h743-workbench — done (c45757a)
- What exists: layout "h7" in Stm32Adc.cs, Stm32H7Pwr.cs, Renode's MCAN as `can1`, `nucleo_h743zi` in appboards.py; Verino eafacfc (settings, sleep, CAN).
- Measured on the board: 11 of 12 features (no RTOS, as on every stand-alone STM32), 23 of 23 part tasks, 58 of 58 pin checks.
- Found by the pin check: `keep_exti` skipped port B, whose block has an empty line in Renode's file.
- Next step will use: `python3 checks/feature_matrix.py --read LOG... --table docs/features.md`, the same for docs/parts.md and docs/pins.md.
- Run: `python3 checks/feature_matrix.py --boards nucleo_h743zi`
