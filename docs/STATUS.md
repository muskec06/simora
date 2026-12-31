# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-38/03](steps/phase-38/03-s3-adc-calibration.md)
**Report counter:** 2/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-30-phase-37-phase-end.md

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
| 38 | Shorter builds, fewer gaps | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 38

| Step | State | Commit |
| --- | --- | --- |
| [38/01-shorter-builds](steps/phase-38/01-shorter-builds.md) | done | 60c19de |
| [38/02-one-name-per-driver](steps/phase-38/02-one-name-per-driver.md) | done | ee4d935 |
| [38/03-s3-adc-calibration](steps/phase-38/03-s3-adc-calibration.md) | pending | |
| [38/04-slow-spots](steps/phase-38/04-slow-spots.md) | pending | |
| [38/05-gate](steps/phase-38/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 37).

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

### phase-38/02 — done (verino ee4d935)
- What exists: `gpio: onboard` (`on_board()` in verino tools/pins.py), `brief_drivers()` → (listed, of the devices), `-t pins` and `-t sim-board` on every platform, chipdata/boards/nucleo_f401re.yaml.
- Checked: one brief without `drivers:` builds on esp32dev, G071RB, nRF52840 and M032SE; the Nucleo pins.h of button come from the solver (a test holds them); 11 button pairs ok, on every board that the example has.
- Next step will use: nothing of this; 38/03 is Simora's S3 ADC model and eFuse.
- Run: `cd ../verino && python3 -m pytest -q tests/test_pins_onboard.py`
- Decision: a device's driver missing from lib/ is told and does not stop the build (it may come from `lib_deps`); no version pin under `drivers:` (verino change note 0041).

### phase-38/01 — done (60c19de)
- What exists: no code; the measurement in docs/steps/phase-38/01-shorter-builds.md, lessons "Where a full scenario run spends its time".
- Measured: 17 % off the ESP-IDF builds, about 12 % off a full run; 1149 pairs ok with it. PlatformIO's cache handed a wrong linker script to console/esp32c6.
- Next step will use: verino tools/drivers.py, tools/pins.py and tools/pins_devices.py (37/01, 37/02).
- Run: `python3 ../verino/tools/drivers.py check ../verino-drivers`
- Decision: T-059, no object cache; the code is dropped again.

### phase-37/05 — done (dcf9837)
- What exists: full Actions run 52826266852 (1149 pairs, 32 jobs), version 0.5.0, phase report, steps of phase 38.
- Measured: one folder for all examples together with PlatformIO's build cache: an ESP-IDF build of another example 35 s instead of 75 (esp32c3, here); either alone saves nothing there.
- Next step will use: `build()` and `built` in checks/verino_examples.py, scripts/parts.py, the numbers in docs/steps/phase-38/01-shorter-builds.md.
- Run: `bash scripts/scenarios.sh weather`
