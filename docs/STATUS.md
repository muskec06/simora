# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-38/05](steps/phase-38/05-gate.md)
**Report counter:** 4/4 finished steps since the last report (interim report at 4; phase report at phase end)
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
| [38/03-s3-adc-calibration](steps/phase-38/03-s3-adc-calibration.md) | done | 132edca |
| [38/04-slow-spots](steps/phase-38/04-slow-spots.md) | done | 185c935 |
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

### phase-38/04 — done (185c935)
- What exists: `SimoraNrfRtc` (simora/engines/NrfCount.cs, in place of Renode's RTC), `Stress.after_cut(what, brief)` and `Stress.works()` in simora/stress.py.
- Measured here: 1.2 s of a polling Arduino sketch on the nRF52840 took 19.0 s, now 10.7 s, with the same numbers printed. The workbench's power-cut test of a polling Blue Pill sketch
  took 118 s, now 83 s (58 virtual seconds, now 42). What is left is the instructions themselves and about 2 us for each register read.
- Checked: 14 pairs and 26 stress runs against broken apps here; on Actions 152 scenario and 75 example pairs, 7 own projects in the page, the nRF52840's features: all ok. In the page's
  own session, side by side: 112.6 s, now 85.7 s (on Actions 139 s after 121 s, on a machine slower for the other boards too). 38/05 writes the phase report; it covers the interim one now due.
- Run: `python3 checks/stress_kinds.py --flash`

### phase-38/03 — done (132edca)
- What exists: QEMU patch 0036 (`simora_esp32s3_adc_code()`, the inverse of ESP-IDF's curve fitting, one-shot and DMA), `esp32s3_efuse_image()` in simora/engines/qemu.py
  (calibration and MAC from the board's name), `board.adc_calibrated: false` (ESP32, S3), spikes/adc-cal.
- Checked: spikes/adc-cal (both units, four attenuations; the twin has no calibration), 134 pairs on Actions and the last one here after a mend of Verino's scenario,
  the features of 5 ESP32 boards and the page.
- Raw codes of the S3 changed (12 dB: 1.65 V was 2179, is 2220; the top is 2912 mV); Verino's analog scenario follows (verino c07f0db).
- Next step will use: nothing of this; 38/04 measures first (Renode's nRF52840 timer, simora's power-cut test).
- Run: `bash scripts/scenarios.sh adc-cal`

### phase-38/02 — done (verino ee4d935)
- What exists: `gpio: onboard` (`on_board()` in verino tools/pins.py), `brief_drivers()` → (listed, of the devices), `-t pins` and `-t sim-board` on every platform, chipdata/boards/nucleo_f401re.yaml.
- Checked: one brief without `drivers:` builds on esp32dev, G071RB, nRF52840 and M032SE; the Nucleo pins.h of button come from the solver (a test holds them); 11 button pairs ok, on every board that the example has.
- Next step will use: nothing of this; 38/03 is Simora's S3 ADC model and eFuse.
- Run: `cd ../verino && python3 -m pytest -q tests/test_pins_onboard.py`
- Decision: a device's driver missing from lib/ is told and does not stop the build (it may come from `lib_deps`); no version pin under `drivers:` (verino change note 0041).
