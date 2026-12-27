# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-30/04](steps/phase-30/04-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-27-phase-29-phase-end.md

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 to 2 | Engines chosen; formats, runner, report; buses and services | done |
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
| 27 | Everything at once, projects that keep their inputs | done |
| 28 | How long the battery lasts | done |
| 29 | Stack and heap from outside | done |
| 30 | Code that never ran | active |
| 31 | Bring your own project | planned |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 30 — Code that never ran

| Step | State | Commit |
| --- | --- | --- |
| [01-code-that-never-ran](steps/phase-30/01-code-that-never-ran.md) | done | 7228cbf |
| [02-lines](steps/phase-30/02-lines.md) | done | 719f5be |
| [03-in-the-workbench](steps/phase-30/03-in-the-workbench.md) | done | 37e93e0 |
| [04-gate](steps/phase-30/04-gate.md) | partial |  |

## Phase 31 — Bring your own project

| Step | State | Commit |
| --- | --- | --- |
| [01-firmware-without-verino](steps/phase-31/01-firmware-without-verino.md) | pending |  |
| [02-vendor-drivers](steps/phase-31/02-vendor-drivers.md) | pending |  |
| [03-start-from-a-folder](steps/phase-31/03-start-from-a-folder.md) | pending |  |
| [04-own-project-in-the-workbench](steps/phase-31/04-own-project-in-the-workbench.md) | pending |  |
| [05-first-user](steps/phase-31/05-first-user.md) | pending |  |
| [06-gate](steps/phase-31/06-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 29).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 49 device models, 48 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 69 evaluation tasks (docs/evals/README.md).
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

### phase-30/04 — partial (9cc6520)
- Full Actions run 52138673773 on 7be8ff1 started; Verino 1fcb1b1 with it (ADC driver only where used, `vr::millis64/micros64`, `vr::Partition`). Phase 31 planned from a
  trial of five projects without Verino (step 01 has the results). spikes/long-run asks the 64-bit clocks for one turn.
- Left: the run's result, generated documents if they changed, phase report, docs/history/phase-30.md complete, STATUS table of phase 30 moved there.

### phase-30/03 — done (37e93e0)
- simora/livecoverage.py (`LiveCoverage`): message `coverage` once a device second; marks beside the editor's lines, "Never ran: …" under the build; assistant's and MCP's action
  `coverage` (functions and lines with their text); task `pump-never-tried`; page cases `cover_c3`, `cover_f411` with twins.
- The build base has -g for the app's files; a kept firmware keeps the app's objects; include/simora-exact (button "Make the lines exact") gives -O0, never by default: it is not the app that ships.
- Cost: none measurable alone on the machine (BlackPill 1.00 of real time with and without, engine 54 to 69 % CPU; C3 14 %; the gateway example equal too).
- Found: after hibernate and wake Renode's hooks were dead and code that ran was called "never ran"; mended, in scenario-blackpill of spikes/coverage.
- Run: `python3 checks/web_page.py --chrome <chrome> cover_c3 cover_f411`
- Open: the first build of each board after this change compiles the framework again (platformio.ini changed).

### phase-30/02 — done (719f5be)
- simora/dwarfline.py `rows(elf)` (DWARF 2 to 5, own reader, no dependency); report `coverage.lines: {file: {ran, never, unsure}}`, `lines_percent`, `lines_exact`; key
  `min_lines_percent`; `--lcov FILE` for `simora run` and `simora coverage`. Needs `build_src_flags = -g`: BlackPill's firmware.bin is the same with and without it.
- checks/coverage_lines.py against gcov, eight builds: with -O0 every line with code agrees (BlackPill, C3); release builds leave 12 to 21 of 38 lines `unsure`, 1 wrong (nRF52840, GCC 7).
- One hook a line, taken away when it fires: no measurable cost (BlackPill 5.8 s without, 5.8 s with it, three runs each).
- Next step will use: `Coverage(firmware, want).report(engine)` in a live session; marks in the editor want -g -O0 for the app's own files (simora/build.py), and the stack grows with -O0.
- Run: `python3 checks/coverage_lines.py blackpill blackpill_o0`
