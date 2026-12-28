# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-31/06](steps/phase-31/06-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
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
| [33/01b-start-from-an-elf](steps/phase-33/01b-start-from-an-elf.md) | pending |  |
| [33/02-platformio](steps/phase-33/02-platformio.md) | pending |  |
| [33/03-i2c-and-spi](steps/phase-33/03-i2c-and-spi.md) | pending |  |
| [33/04-adc-pwm-page-gate](steps/phase-33/04-adc-pwm-page-gate.md) | pending |  |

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

### phase-33/01a — done (b19d736), while phase 31's last full run went on
- `platform: "numicro:M032SE3AE"`: Numicro.cs (`SimoraNumicroSys` holds clocks, locks, pin functions; every unit asks it with `Clocked`, `HasPin`), numicro.py (`part`, `signals`, `generate`).
- Seven of Nuvoton's samples run as they come (UART, GPIO twice, TIMER twice, WDT, PLL), and setup.c with three ways to forget something: ten pairs. Reset values from the manual, Rev 2.02.
- Next step will use: `sysbus.sys Report`, `numicro.signals()`, check.py `_numicro`. Run: `bash scripts/scenarios.sh nuvoton`
- Open: power-down only idles; units without a model keep what is written (docs/limits.md).

### phase-31/05b — done (899e029)
- `bus: spi` with `pins: {sck, mosi, miso}`: SPI by hand on QEMU (patch 0033, `wires_update`) and Renode (PinParts.cs `WireEdge`); bridge.py `ahead` answers a byte before it is in, `wire_edges` says
  how a part hears its clock. Adafruit's MAX31855 example as it comes: right on an ESP32-S3 and a BlackPill. spikes/spi-hand: four modes, three parts, eight boards.
- `simora init` names the pins; the page asks for them when the firmware set up no SPI unit (appparts.py `HAND`, `connections`). The SX1262 no longer answers its first byte with what it says.
- Not on the C5 and C6 (a pin change reaches a part 2 to 7 us late), and no software I2C (docs/limits.md). Run: `bash scripts/scenarios.sh spi-hand`
- Next step will use: the full run of this step (new engine key, about 2 h).

### phase-31/05 — done (7153870)
- docs/start.md, tried by agents that saw only it and a project of somebody else's: BME280 on a BlackPill (green after 82 s, red twin after 91), ESP-IDF i2c_basic with an MPU6050 on a C3
  (178, 184), DHT22 on a C6 (108, 121): 3 of 3. A fourth, on the mended page: a MAX31855 on an S3 by software SPI: not possible → 05b. Agents, not people: a person is slower.
- Mended: steps in a row find lines of one burst (runner.py `_uart_at`); hints on a part nobody asked, a line that came too early, a firmware that stopped itself (runexpect.py `silent_parts`,
  `restarts`); BME280 read before its first result (`model.early`, report `early_reads`); `simora models NAME` (`model.describe`); an unknown key is answered with the known ones.
- Next step will use: PinParts.cs `HxEdge`, `Sr165`; QEMU patches 0003, 0005; esp-part/pins.c. Run: `python -m simora models max31855`
- Open: Adafruit's bme280test reads 100 ms after it starts a measurement that can take 112.8 ms; the C3's cycle counter runs through a software reset on QEMU (docs/limits.md).
