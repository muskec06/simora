# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-42/01](steps/phase-42/01-supply-stm32.md)
**Report counter:** 0/4 finished steps since the last report (interim report at 4; phase report at phase end)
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
| [42/01-supply-stm32](steps/phase-42/01-supply-stm32.md) | pending | |
| [42/02-supply-esp32-nrf](steps/phase-42/02-supply-esp32-nrf.md) | pending | |
| [42/03-supply-workbench](steps/phase-42/03-supply-workbench.md) | pending | |
| [42/04-stretched-clock-units](steps/phase-42/04-stretched-clock-units.md) | pending | |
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

### phase-41/05 — done (79910b8)
- What exists: version 0.9.0, phase report, the steps of phase 42; full Actions run 53066207417 (1184 pairs; the job with two misnamed twins green in 53080049444), tests/test_twins.py.
- Next step will use: `supply()` in simora/engines/renode.py, the step `supply` in simora/runner.py and check.py, `Supply()` in Numicro.cs as the pattern (42/01).
- Run: `python3 -m simora run spikes/nuvoton/sim/scenario-bod-wake.yaml`

### phase-41/04 — done (737dfe5)
- What exists: `SimoraNumicroRtc`, `Supply()` with brown-out detector and low voltage reset in simora/engines/Numicro.cs, the ADC's band gap, the step `supply: 2.4`; in spikes/nuvoton cell.c, clock.c and fourteen scenarios.
- Nuvoton's RTC_Alarm_Wakeup, RTC_Time_Display and SYS_BODWakeup run unchanged; the alarms come at 5.0 and 15.0 s.
- Found on the way: an ADC opened before ADC_POWER_ON waits a second for its calibration; the failure says so now ("ADEN").
- Run: `python3 -m simora run spikes/nuvoton/sim/scenario-cell.yaml`
- Open: the workbench has no control for the supply; waking by the comparators.

### phase-41/03 — done (722b587)
- What exists: QEMU patch 0039, `HoldI2c()` in PinParts.cs, `hold_wires()` in both engines, the fault `stretching`, `holds()` in simora/faults.py, `simora stress` and the page's buttons on buses driven by hand; spikes/i2c-hand-held.
- Decision: BlackPill, ESP32-C3 and ESP32 instead of a C6: esp-emulator has no software I2C.
- Run: `python3 -m simora stress spikes/i2c-hand-held/sim/scenario-esp32c3-sda.yaml`
- Open: a stretched clock on the chips' own I2C units.
