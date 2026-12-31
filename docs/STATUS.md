# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-40/02](steps/phase-40/02-uart-times.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-31-phase-39-phase-end.md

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
| 40 | Exact times, cheaper restarts | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 40

| Step | State | Commit |
| --- | --- | --- |
| [40/01-cheap-restarts](steps/phase-40/01-cheap-restarts.md) | done | cd6d8b8 |
| [40/02-uart-times](steps/phase-40/02-uart-times.md) | pending | |
| [40/03-firmware-sets-the-clock](steps/phase-40/03-firmware-sets-the-clock.md) | pending | |
| [40/04-c5-c6-buses](steps/phase-40/04-c5-c6-buses.md) | pending | |
| [40/05-gate](steps/phase-40/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 39).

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

### phase-40/01 — done (cd6d8b8)
- What exists: `HOPELESS` in simora/runner.py (a step ends after 200 restarts within it), `vectors_in_flash()` in simora/engines/renode.py (the reset macro without the ELF), `Count()` in
  simora/engines/Dwt.cs, spikes/cycle-counter, scenarios in spikes/restart.
- Measured: a start 50 to 40 ms (BlackPill), 113 to 97 (nRF52840); the aim of a third was not reached, the rest is the firmware's waiting. A read of CYCCNT 13 to 1.8 us.
- Checked: 415 pairs on Actions, and the jobs scan, missing, init own, stress.
- Next step will use: `_read_uart()` in simora/runner.py, `_copy_uart()` in simora/engines/espemu.py, `CreateFileBackend` in simora/engines/renode.py (40/02).
- Run: `python3 -m simora run spikes/restart/sim/scenario-blackpill_f411ce-fail.yaml`

### phase-39/06 — done (3a5831a)
- What exists: full Actions run 53000933341 (1161 pairs, 33 of 33 jobs), version 0.7.0, phase report, the steps of phase 40.
- Next step will use: `self._reset` in simora/engines/renode.py (the reset macro), spikes/restart (40/01).
- Run: `python3 -m simora run spikes/deadline/sim/scenario-blackpill_f411ce-pin.yaml`

### phase-39/05 — done (3a5831a)
- What exists: `end`, `start` and `self._met` in `steps()` of simora/runner.py; a match of a pin carries its exact time (`t`, simora/runexpect.py); spikes/deadline (three engines), tests/test_windows.py.
- Measured: 757 reports, about 2800 steps with a window: 15 found behind it, 14 of them lines whose time is only the slice's end, one a false alarm. No scenario needed a new window.
- Checked: of the six twins that miss by 20 ms the old code let four pass, the new one none.
- Open: a line of the console has no time of its own, so a window behind it begins up to 100 ms late (40/02).
