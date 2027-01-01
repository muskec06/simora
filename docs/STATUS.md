# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-46/03d](steps/phase-46/03-known-libraries.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-01-phase-46-interim.md

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 to 2 | Engines chosen; formats, runner, report; buses and services | done |
| 3 | Workbench, assistant, modem | done; the rest is under "Waiting" |
| 4 | Consolidation | done |
| 5 | Hardware parity | 03 waits for boards |
| 6 | MCU and driver range | done |
| 8 | Strict chip setup, loose ends | done |
| 9 to 14 | First use of the workbench; every pin, part and Verino feature on every board; STM32H743; FreeRTOS | done |
| 15 to 20 | Time to the first run; parts that fail, a stuck I2C bus, one command against every failure; long runs, cold starts | done |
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
| 42 | The supply falls, the clock is stretched | done |
| 43 | The app that is warned, the bus that is held | done |
| 44 | A byte takes its time | done |
| 45 | The console over USB | done |
| 46 | The firmware comes first (T-060) | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 46 — The firmware comes first (T-060)

| Step | State | Commit |
| --- | --- | --- |
| [46/01-timing-in-the-workbench](steps/phase-46/01-timing-in-the-workbench.md) | done | 8ab0851 |
| [46/02-margins-in-scenarios](steps/phase-46/02-margins-in-scenarios.md) | done | 84a789e |
| [46/03a-known-libraries, I2C](steps/phase-46/03-known-libraries.md) | done | 0add5de |
| [46/03b-known-libraries, engines](steps/phase-46/03-known-libraries.md) | done | 8736b79 |
| [46/03c-known-libraries, SPI and pins](steps/phase-46/03-known-libraries.md) | done | e9fe469 |
| 46: [03d serial and network, 03e ESP-IDF](steps/phase-46/03-known-libraries.md), [04 CubeMX](steps/phase-46/04-a-cubemx-project.md), [05 gate](steps/phase-46/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 45).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
- `simora init|run|check|live|serve|app|eval|tool|mcp|bom|models|setup|doctor`; 52 device models, 51 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 71 evaluation tasks (docs/evals/README.md).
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

### phase-46/03c — done (e9fe469)
- What exists: 19 more libraries in spikes/libraries (`Lib` takes wires as well as an address; `PINS`, `SERVICES`, `FLAGS`, `known()`, `other_steps`), docs/libraries.md: 99 of 104 rows, 5 are the libraries' own limits (`GAPS`).
- Mended: the clock of the ESP32-C3 (QEMU patch 0046), Search ROM of the DS18B20 (0047, PinParts.cs), edges of pin parts on Renode timed to the instruction, the ILI9341's mirrored glass, the SX1262's name, MAX17048.
- Verino: `tft` showed an ILI9341 mirrored; mended in verino-drivers 8ebc9ec.
- Next step will use: `SERVICES` for services of a scenario; a library without a part has an empty model.
- Run: `python3 checks/libraries.py --check` (4 minutes, after `pio run` in the spike)

### phase-46/03b — done (8736b79)
- What exists: I2C time and refused bytes in Stm32I2c.cs, Stm32I2cV2.cs, SocketI2C.cs; QEMU patch 0045; `i2c_refused` of a model (bytes whose last one the part refuses); spikes/i2c-time.
- docs/libraries.md: 60 of 60; `GAPS` in gen.py is empty.
- Judged: run 53189753289; its page job was red because checks/heap_loss.py had lost its longer run in 46/02, mended.
- Next step will use: `Lib` and `SKETCHES` in spikes/libraries/gen.py, which know I2C parts only.
- Run: `python3 checks/libraries.py --check`
- Open: nRF52840, Nuvoton and i.MX RT units know no refused byte.

### phase-46/03a — done (0add5de)
- What exists: spikes/libraries (`gen.py`: `Lib`, `SKETCHES`, `GAPS`, `scenario()`), checks/libraries.py (each library with its own twin) → docs/libraries.md: 30 libraries, two boards, 56 of 60 run.
- Seven faults were the models': simora/secondaddr.py (`SECOND`: FRAM identity at 7Ch, `Mpu9250` with its AK8963), DATA_RDY, SCD4x settings and modes, VL53L0X for ST's API, INA219/226 held results, AHT20.
- Next step will use: `GAPS` in gen.py; what goes away there must appear in the table.
- Run: `python3 spikes/libraries/gen.py && python3 checks/libraries.py --check` (about a minute, after `pio run` in the spike)
- Open: MAX17048 (a refused byte), FRAM identity on QEMU (addresses above 77h), Adafruit_VL53L0X on STM32 (I2C without time): 46/03b.
