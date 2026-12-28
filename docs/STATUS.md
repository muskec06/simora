# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-32/03a](steps/phase-32/03a-arm64-and-windows.md)
**Report counter:** 2/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-28-phase-33-phase-end.md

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
| 30 | Code that never ran | done |
| 31 | Bring your own project | done |
| 33 | Nuvoton NuMicro, PlatformIO | done |
| 32 | Installation in one command | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 32

| Step | State | Commit |
| --- | --- | --- |
| [32/01-engines-without-a-compiler](steps/phase-32/01-engines-without-a-compiler.md) | done | 2c2502d, 9360302 |
| [32/02-one-command](steps/phase-32/02-one-command.md) | done | f234ae9, 156aa48 |
| [32/03a-arm64-and-windows](steps/phase-32/03a-arm64-and-windows.md) | partial | |
| [32/03b-macos](steps/phase-32/03b-macos.md) | pending | |
| [32/04-gate](steps/phase-32/04-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 31, 33).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
- `simora init|run|check|live|serve|app|eval|tool|mcp|bom|models|setup|doctor`; 49 device models, 48 twin-checked, none against hardware.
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

### phase-32/02 — done (f234ae9, 156aa48)
- simora/install.py: `engine(var)` (variable, then cache folder), `missing(var)`, `setup`, `doctor`, `qemu_pack`; `QEMU_PACK` holds the pack's name with the hash of the patches (a test compares it).
- `scripts/wheel.sh OUT`: the wheel, 1.1 MB, from the files git knows; proof.json holds the evidence, `simora.data()` finds models and schemas. Not in it: QEMU patches, tests, eval tasks, Verino.
- scripts/setup.sh and scripts/env.sh find the same places; `SIMORA_QEMU_PACK=<folder>` spares the QEMU build.
- Next step will use: `checks/wheel_setup.sh WHEEL PACK [image]` (Actions: qemu-pack.yml, job `wheel`). Run: `simora doctor`
- Clean containers (Ubuntu 22.04 and 24.04, Debian 12, Fedora 42; run 52316987624): setup 1 to 3 s (75 MB to download), first `simora init` 75 s (PlatformIO fetches its tools, 2.1 GB on disk), run 3 s, the twin fails.
- Found there: Python 3.10.12 refuses links that Renode's archive has; Fedora reaches the package by a link (lib64) and shared C# text was left out.
- Open: where the wheel and the archive are served (owner); arm64 not packed yet.

### phase-32/01 — done (2c2502d, 9360302)
- scripts/qemu-pack.sh packs the patched QEMU with its libraries, licences and source (14 MB, 44 MB unpacked); checks/qemu_pack.sh tries it in clean containers.
- The flash image is put together by qemu.py itself, byte for byte as esptool did (60 builds, five chips): no esptool is needed to run.
- Proven on Actions (qemu-pack.yml, job `try`): Ubuntu 22.04 and 24.04, Debian 12, Fedora 42; three chips, pairs, no compiler.

### phase-33/04 — done (094b994)
- Numicro.cs `SimoraNumicroAdc` (all four modes, differential, comparators, calibration, triggers from TIMER and PWM) and `SimoraNumicroPwm` (PWM0/1; `basic`: BPWM0/1; pairs with dead time).
- `analog` steps on PB0..PB15 and `expect: pwm` work. Nuvoton's ADC and PWM samples plus spikes/nuvoton/analog.c: eight new pairs.
- The page: appboards.py `OWN_BOARDS` (chips without a Verino backend, for `simora app --project` only), the board's connectors in hwcatalog.py `BOARD_EXTRA`.
- Run: `bash scripts/scenarios.sh nuvoton`; `python3 checks/own_page.py numaker_m032se`
- Found: Nuvoton's package since c314cbf sets no level at zero and period, so two of its PWM samples make no wave by the manual (docs/lessons.md); not tried on a board.
- Full Actions run 52302349827. The own-page job went red once there, on a wait of 240 s that the power cuts outlasted (f034d2f).
