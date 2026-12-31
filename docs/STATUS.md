# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-39/02](steps/phase-39/02-software-i2c-page.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-31-phase-38-phase-end.md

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
| 32 | Installation in one command | done |
| 34 | Nuvoton M031 in depth | done |
| 35 | What the newcomers missed | done |
| 36 | Verino on the NuMicro M031/M032 (T-055) | done |
| 37 | Drivers say what they need (T-057) | done |
| 38 | Shorter builds, fewer gaps | done |
| 39 | Closer to the chip and to own projects | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 39

| Step | State | Commit |
| --- | --- | --- |
| [39/01-speed-follows-clock](steps/phase-39/01-speed-follows-clock.md) | done | f51009e |
| [39/02-software-i2c-page](steps/phase-39/02-software-i2c-page.md) | done | 1019f0f |
| 39/03 missing SPI part: [03a Renode](steps/phase-39/03a-missing-spi-part-renode.md), [03b ESP32](steps/phase-39/03b-missing-spi-part-esp.md) | done | 4b82b5f, d3c457b |
| [39/04-pin-scan](steps/phase-39/04-pin-scan.md) | done | dd5a435 |
| [39/05-exact-windows](steps/phase-39/05-exact-windows.md) | pending | |
| [39/06-gate](steps/phase-39/06-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 38).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
- `simora init|run|check|live|serve|app|eval|tool|mcp|bom|models|setup|doctor`; 52 device models, 51 twin-checked, none against hardware.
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
- An object cache for the ESP-IDF builds of a full run: 12 % saved, stale linker scripts (T-059).
- `icount: off` for speed: Simora's run control stops working.

## Handoff notes (last 3)

### phase-39/04 — done (dd5a435)
- What exists: `Scan._between_starts()`, `Scan.add()` and `restarts(run)` in simora/pinscan.py, `registers_of()` in simora/engines/espemu.py, spikes/restart (six boards, restart at once or after 300 ms),
  `again()` in checks/pin_scan.py, the job "scan" on Actions.
- Checked: 26 firmwares here, `simora init` on spikes/restart (C6, BlackPill): bus, pins and the line for the missing part are right.
- Next step will use: `advance()` and `QUANTUM` in simora/runner.py, the matching of steps in simora/runexpect.py (39/05).
- Run: `python3 checks/pin_scan.py esp32c6_now blackpill_f411ce_now`
- Open: each restart costs Renode 50 ms of computer time (the ELF is loaded again), so a scenario of 15 s with an app that restarts at once is slow.

### phase-39/03 (03a, 03b) — done (4b82b5f, d3c457b)
- What exists: `spi_nobody()` of the three engines (simora/engines/SpiNobody.cs, QEMU patch 0037, `_spi_unowned()` in espemu.py) -> {bus: (bytes, {pin: (bytes, falls)})}; `spi_notes()` and `missing_select()` in
  simora/runexpect.py; `missing(asked, elf, sent)` in simora/init.py; the same note in the page.
- Checked: `spi-*` cases on 5 Renode and 5 ESP32 boards: bus and chip select named without the part, not with it; own-idf, whose SPI unit drives the select, too. A slept live session still tells it.
- Next step will use: `Scan` in simora/pinscan.py, `listen()` in simora/init.py (39/04).
- Run: `python3 checks/init_missing.py spi-f411 spi-c3 spi-c6`
- Open: on the C5 and C6 a bus with parts is not heard, and a select driven by the unit is not named.

### phase-39/02 — done (1019f0f)
- What exists: `hand_i2c(pins, buses)` in simora/pinscan.py (also used by `simora init`), `HAND_I2C` in simora/appparts.py, `ownBus()` in simora/web/page/js/bench.js, `by_hand()` in checks/own_page.py.
- An I2C part of an own project has a bus list: the chip's units, "By hand" on the two proposed pins in both orders, "By hand" on pins of choice. Not on the C5 and C6.
- Checked: spikes/i2c-hand in the page on BlackPill (Renode) and ESP32-C3 (QEMU): the sensor's 500 mg are read; with SDA and SCL exchanged nobody answers.
- Next step will use: `Scan.found`, `missing()` in simora/init.py and the hint in simora/runexpect.py (39/03).
- Run: `python3 checks/own_page.py --chrome /opt/pw-browsers/chromium blackpill_f411ce`
- Open: the "Holds bus" fault is not offered on such a bus.
