# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-42/05](steps/phase-42/05-gate.md)
**Report counter:** 4/4 (the phase report follows with 42/05) finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-01-phase-41-phase-end.md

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
| 41 | The clocks of every board, and what wakes or holds it | done |
| 42 | The supply falls, the clock is stretched | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 42

| Step | State | Commit |
| --- | --- | --- |
| [42/01-supply-stm32](steps/phase-42/01-supply-stm32.md) | done | c26613f |
| [42/02-supply-esp32-nrf](steps/phase-42/02-supply-esp32-nrf.md) | done | fc3a409 |
| [42/03-supply-workbench](steps/phase-42/03-supply-workbench.md) | done | fb0dcbc |
| [42/04-stretched-clock-units](steps/phase-42/04-stretched-clock-units.md) | done | fb0dcbc |
| [42/05-gate](steps/phase-42/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 41).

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

### phase-42/04 — done (fb0dcbc)
- What exists: `SimoraI2cHold` holds SDA or SCL (`hold_bus(bus, line)` in all engines), QEMU patch 0041 (`esp32_i2c_hold`, the units' own time-out), `holds()` with `stretching` for every I2C unit but the C5's and C6's; spikes/faults `*-stretched` on nine boards.
- Verino needed no change: every backend's transfer ends with an error in its time and reads on when the clock is free.
- Run: `python3 -m simora run spikes/faults/sim/scenario-esp32-stretched.yaml`
- Open: a part that stops in the middle of a byte; `stuck` on the ESP32 family's own units; the STM32's TIMEOUTR.

### phase-42/03 — done (fb0dcbc)
- What exists: `supply` as a message of the live session (`set_supply()` in simora/livepower.py), the slider over the board, kept with the project and its scenario (keptinputs.py), `sags()` and `Stress.sag()` in simora/stress.py, app 5 of spikes/stress, the page cases supply_c3 and supply_f411.
- Next step will use: `holds()` in simora/faults.py, `hold_wires()` and `hold_bus()` in the engines.
- Run: `python3 checks/web_page.py --chrome <chrome> supply_f411`; `python3 checks/stress_kinds.py --boards blackpill`
- Open: waking the M031 by its comparators: they have no model at all yet, so it is a step of its own.

### phase-42/02 — done (fc3a409)
- What exists: QEMU patch 0040 (`SimoraBod` in hw/misc/simora_clock.c), `supply()` in simora/engines/qemu.py, `Supply()` in NrfPower.cs with the locked flash controller, `has_supply()` in check.py; spikes/brownout, spikes/supply (was stm32-supply).
- A sag that outlasts ESP-IDF's restart reads as a power-on on the S3 and C3: the bootloader leaves the whole-chip reset on. esp-emulator has no supply, so none for the C5 and C6.
- Run: `python3 -m simora run spikes/brownout/sim/scenario-esp32c3.yaml`
