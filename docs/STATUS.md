# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-35/02](steps/phase-35/02-init-says-more.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-29-phase-34-phase-end.md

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
| 35 | What the newcomers missed | active |
| 36 | Verino on the NuMicro M031/M032 (T-055) | [planned](steps/phase-36/01-numicro-first-app.md) |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 35

| Step | State | Commit |
| --- | --- | --- |
| [35/01-imu-family](steps/phase-35/01-imu-family.md) | done | 40c9595 |
| [35/02-init-says-more](steps/phase-35/02-init-says-more.md) | pending | |
| [35/03-software-i2c](steps/phase-35/03-software-i2c.md) | pending | |
| [35/04-verino-imxrt](steps/phase-35/04-verino-imxrt.md) | pending | |
| [35/05-gate](steps/phase-35/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 34).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
- `simora init|run|check|live|serve|app|eval|tool|mcp|bom|models|setup|doctor`; 51 device models, 50 twin-checked, none against hardware.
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

### phase-35/01 — done (40c9595)
- What exists: models mpu6500 (70h) and mpu9250 (71h), class `Mpu6500` in models/mpu6050.py; `simora models NAME` prints "Its identity: 0x71 at register 0x75".
- spikes/imu: ESP-IDF's i2c_basic compiled from PlatformIO's copy, nothing of it here. verino-drivers `mpu6050` 0.2.0 takes all three chips and sees a short loss of power on the newer two:
  spikes/i2c-mpu6050 `scenario-blackpill-mpu6500`, `scenario-esp32c3-mpu9250`. Run: `bash scripts/scenarios.sh imu i2c-mpu6050`
- Next step will use: `describe()` in simora/model.py, simora/init.py (first run), the engines' I2C bridges for addresses that nobody answered.
- Open: the MPU-9250's magnetometer; the MPU-6500's own register map was not at hand (InvenSense's site is down), its value of PWR_MGMT_1 after reset is the MPU-9250's.

### phase-34/08 — done (1c525e0, ac307f4)
- What exists: version 0.2.0 with its CHANGELOG entry; docs/reports/2026-12-29-phase-34-phase-end.md; phase 35's step files (written with the plan).
- Full run 52481088647: 1068 pairs, none failed. Its one red job was a stale check: checks/own_page.py `CHIPS` now knows the M032's battery estimate (run 52483905011 green).
- Lesson: a chip that gets currents in battery.py needs its line in `CHIPS` in the same step.
- verino-drivers' CI had been red since 2026-12-25 (pins of the sx1262 example), unseen: after a push there, look at its CI too. Corrected in 0072a82.
- Next step will use: the MPU-6050 model and its scenarios (`python3 scripts/map.py`), docs/steps/phase-35/01-imu-family.md.
- Run: `bash scripts/check.sh`

### phase-34/07b — done (30441f0)
- What exists: `SimoraNumicroUsci` as an I2C master (FUNMODE 4: PTRG, STA, STO, AA; flags, interrupts, time-out TOCNT, held bus); numicro.py `on_i2c(part)`: on a USCI a part with `address` is on I2C, one with `cs` on SPI.
- spikes/nuvoton/bus.c with -DUSCI: both units as I2C, four twins, a held bus freed by hand; Nuvoton's USCI_I2C_EEPROM, _Master, _SingleByte_Master, _MultiBytes_Master: four pairs. Run: `bash scripts/scenarios.sh nuvoton`
- Corrected: USCI_PROTCTL's reset value is SPI's only in SPI (0 as UART and I2C); before, a UART had waking by data on.
- Next step will use: 34/08 closes the phase (0.2.0, CHANGELOG, report, phase 35's step files).
- Open: I2C slave, monitor, waking by address; SPI slave and half duplex on the USCI.
