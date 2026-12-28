# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-31/06](steps/phase-31/06-gate.md)
**Report counter:** 6/4, the phase 31 report covers them finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-28-phase-31-interim-2.md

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
| 31 | Bring your own project | active: the gate |
| 33 | Nuvoton NuMicro, PlatformIO | active |
| 32 | Installation in one command | after 33 |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: the gate of phase 31, then phase 33

| Step | State | Commit |
| --- | --- | --- |
| [06-gate](steps/phase-31/06-gate.md) | pending |  |
| [33/01a-the-chip](steps/phase-33/01a-the-chip.md) | done | b19d736 |
| [33/01b-start-from-an-elf](steps/phase-33/01b-start-from-an-elf.md) | done | 6909784 |
| [33/02-platformio](steps/phase-33/02-platformio.md) | done | 98db6d8 |
| [33/03-i2c-and-spi](steps/phase-33/03-i2c-and-spi.md) | done | 28d7365 |
| [33/04-adc-pwm-page-gate](steps/phase-33/04-adc-pwm-page-gate.md) | partial | 094b994 |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 30).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 49 device models, 48 twin-checked, none against hardware.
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

### phase-33/04 — partial (094b994)
- Numicro.cs `SimoraNumicroAdc` (all four modes, differential, comparators, calibration, triggers from TIMER and PWM) and `SimoraNumicroPwm` (PWM0/1; `basic`: BPWM0/1; pairs with dead time).
- `analog` steps on PB0..PB15 and `expect: pwm` work. Nuvoton's ADC and PWM samples plus spikes/nuvoton/analog.c: eight new pairs.
- The page: appboards.py `OWN_BOARDS` (chips without a Verino backend, for `simora app --project` only), the board's connectors in hwcatalog.py `BOARD_EXTRA`.
- Run: `bash scripts/scenarios.sh nuvoton`; `python3 checks/own_page.py numaker_m032se`
- Found: Nuvoton's package since c314cbf sets no level at zero and period, so two of its PWM samples make no wave by the manual (docs/lessons.md); not tried on a board.
- Left: full Actions run, phase report, history.

### phase-33/03 — done (28d7365)
- Numicro.cs `SimoraNumicroI2c` (I2C0, I2C1; status codes, SI, STO, time-out, `BusHeld`) and `SimoraNumicroSpi` (SPI0, QSPI0 with one line; FIFOs, own select or a GPIO, 8 to 32 bits).
- They tell the parts' bridges mode and rate themselves (`BusHz`, `SpiMode`; SocketI2C.cs and SocketSPI.cs, `Rate "unit"`). Bus names in scenarios: i2c0, i2c1, spi0, qspi0.
- Four of Nuvoton's master samples run as they come (I2C_EEPROM, two I2C masters, SPI_MasterFIFOMode); spikes/nuvoton/bus.c has three parts and one mistake per build: nine new pairs.
- Next step will use: `NOT_YET` in numicro.py (adc, pwm0, bpwm0 ...), check.py `_numicro`. Run: `bash scripts/scenarios.sh nuvoton`
- Open: slaves, SMBus, PDMA, half duplex, dual and quad QSPI (docs/limits.md): the package's two flash samples do not run.

### phase-33/02 — done (98db6d8)
- `pio run -t simulate`: sim/simora_pio.py (written by `simora init`, init.py `PIO_LINK`, `pio_link`) loads simora/pio/simulate.py from where pio.json in the cache folder says. docs/platformio.md
- simora/pio/numicro: PlatformIO platform for the M031 and M032, used as `symlink://`; framework `stddriver` fetches Nuvoton's package by commit. spikes/nuvoton/src: an app of our own, two boards.
- Next step will use: spikes/nuvoton (platformio.ini for our apps, build.sh for Nuvoton's samples). Run: `python3 checks/pio_target.py nuvoton wrong`
- Open: the click in VS Code, the i.MX RT and Windows not tried; no upload; publishing the platform waits for the owner.
