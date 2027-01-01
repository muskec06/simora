# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-41/02](steps/phase-41/02-spikes-without-fixed-clocks.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-01-phase-40-phase-end.md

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
| 39 | Closer to the chip and to own projects | done |
| 40 | Exact times, cheaper restarts | done |
| 41 | The clocks of every board, and what wakes or holds it | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 41

| Step | State | Commit |
| --- | --- | --- |
| [41/01-h743-f767-clocks](steps/phase-41/01-h743-f767-clocks.md) | done | 7ac4717 |
| [41/02-spikes-without-fixed-clocks](steps/phase-41/02-spikes-without-fixed-clocks.md) | pending | |
| [41/03-software-i2c-faults](steps/phase-41/03-software-i2c-faults.md) | pending | |
| [41/04-m031-waking](steps/phase-41/04-m031-waking.md) | pending | |
| [41/05-gate](steps/phase-41/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 40).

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

### phase-41/01 — done (7ac4717, verino 9057a8e)
- What exists: spikes/wrong-pll (F767, H743, F411), simora/appboards.py and Verino's 20 scenarios of both boards without `systick_hz` and `timer_hz`.
- Found: ClockTree.cs has followed both families since phase 31; only the keys, given everywhere, switched it off. An Arduino sketch runs the H743 at 480 MHz, not at the 400 of the key.
- Measured: with three quarters of the PLL 1 kHz is 750 Hz, on the H743 740 (37/50), as the formula says.
- Run: `python3 -m simora run spikes/wrong-pll/sim/scenario-nucleo_h743zi-fail.yaml`
- Open: PLL2 and PLL3 of the H7.

### phase-40/05 — done (aa3d087)
- What exists: version 0.8.0, phase report, the steps of phase 41; full Actions run 53046504749 (1168 pairs; 32 of 33 jobs, the last one, missing, green in 53060458730).
- Next step will use: ClockTree.cs (`Speed()`), simora/stm32gen.py, the platform files of the H743 and F767 (41/01).
- Run: `python3 -m simora run spikes/power-time/sim/scenario-nucleo_h743zi.yaml`

### phase-40/04 — done (fc0eacb, 1ba8141)
- What exists: `_ask_free()` and `_by_gpio` in simora/engines/espemu.py (free pins are claimed once every part's select was driven as a GPIO), the unit's own select from the pin matrix in `spi_nobody()`,
  `board_pins()` in simora/runutil.py, cases `spi-idf-*` and `two-*` in checks/init_missing.py.
- Checked: own-idf without its flash and a bus with one of two parts, on both chips; 23 passing SPI scenarios of both chips get no note.
- Open: a part whose select the unit drives itself keeps the other pins of its bus unheard.
- Run: `python3 checks/init_missing.py two-c6 spi-idf-c5`
