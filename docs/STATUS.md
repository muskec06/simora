# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-34/01](steps/phase-34/01-imu-family.md), if the owner does not put Nuvoton M480 first
**Report counter:** 0/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-28-phase-32-phase-end.md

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
| 32 | Installation in one command | done but for the last job of run 52336536084 |
| 34 | What the newcomers missed | planned; the owner may put Nuvoton M480 first |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 34 (planned)

| Step | State | Commit |
| --- | --- | --- |
| [34/01-imu-family](steps/phase-34/01-imu-family.md) | pending | |
| [34/02-init-says-more](steps/phase-34/02-init-says-more.md) | pending | |
| [34/03-software-i2c](steps/phase-34/03-software-i2c.md) | pending | |
| [34/04-gate](steps/phase-34/04-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 33).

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

### phase-32/04 — done (e462a05, 2648500)
- Three newcomers (agents, not people) with nothing but docs/start.md, the wheel and the QEMU archive in an empty home: MAX31855 on an S3 (green after 40 s, red twin after 42),
  BME280 on a BlackPill (75, 81), ESP-IDF i2c_basic on a C3 (94, 96): 3 of 3. PlatformIO's compilers were there already.
- Mended: `simora docs <page>` (the wheel had no pages), PlatformIO in the first block, a library's default address, a part without a model (check.py, model.py `no_model`), `next: simora run`.
- Open: no MPU-6500/9250 (mpu6050 answers with its own WHO_AM_I); `simora init` does not say that a firmware aborts after its first line.
- Full Actions run 52336536084: 30 of 31 jobs green, the last one still going; 990 scenario pairs, none failed. Report: docs/reports/2026-12-28-phase-32-phase-end.md

### phase-32/03a — done (c95dc74), 03b — done (2b223e0)
- arm64 Linux: pack, containers and the three commands are green (qemu-pack.yml, matrix). WSL2 on Actions' Windows: the three commands, and the page opens from Windows (run 52333670998); at first it did not, because
  `<environment>/bin/simora` did not find the PlatformIO beside it (install.py `platformio()`).
- Mac (macOS 15, Apple chip): the three commands with both projects, Homebrew moved away; install.py `unpack_dmg`, scripts/qemu-pack.sh packs with its libraries inside. Run: other-computers.yml
- Open: no simulated Wi-Fi on a Mac (netns.py says so); gdbwait.py's netstat was not tried on one. A Mac job often waits long for a free computer.
