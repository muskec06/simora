# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-31/05b](steps/phase-31/05b-buses-by-hand.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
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
| 31 | Bring your own project | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 31 — Bring your own project

| Step | State | Commit |
| --- | --- | --- |
| [01a-firmware-without-verino](steps/phase-31/01a-firmware-without-verino.md) | done | c57e22d |
| [01b-the-clock-the-firmware-set](steps/phase-31/01b-the-clock-the-firmware-set.md) | done | c57e22d |
| [01c-other-tools-and-chips](steps/phase-31/01c-other-tools-and-chips.md) | done | 6bfd407 |
| [02a-stm32-hal](steps/phase-31/02a-stm32-hal.md) | done | cb70090 |
| [02b-esp-idf-drivers](steps/phase-31/02b-esp-idf-drivers.md) | done | 3ea9154 |
| [02c-arduino-libraries](steps/phase-31/02c-arduino-libraries.md) | done | a02e90c |
| [03-start-from-a-folder](steps/phase-31/03-start-from-a-folder.md) | done | 98453d8 |
| [04a-own-project-in-the-workbench](steps/phase-31/04a-own-project-in-the-workbench.md) | done | c622077 |
| [04b-own-buses-and-pins](steps/phase-31/04b-own-buses-and-pins.md) | done | ccb0d7e |
| [04c-own-project-the-rest](steps/phase-31/04c-own-project-the-rest.md) | done | 198f79f |
| [05-first-user](steps/phase-31/05-first-user.md) | done | 7153870 |
| [05b-buses-by-hand](steps/phase-31/05b-buses-by-hand.md) | pending |  |
| [06-gate](steps/phase-31/06-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 30).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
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

### phase-31/05 — done (7153870)
- docs/start.md, tried by agents that saw only it and a project of somebody else's: BME280 on a BlackPill (green after 82 s, red twin after 91), ESP-IDF i2c_basic with an MPU6050 on a C3
  (178, 184), DHT22 on a C6 (108, 121): 3 of 3. A fourth, on the mended page: a MAX31855 on an S3 by software SPI: not possible → 05b. Agents, not people: a person is slower.
- Mended: steps in a row find lines of one burst (runner.py `_uart_at`); hints on a part nobody asked, a line that came too early, a firmware that stopped itself (runexpect.py `silent_parts`,
  `restarts`); BME280 read before its first result (`model.early`, report `early_reads`); `simora models NAME` (`model.describe`); an unknown key is answered with the known ones.
- Next step will use: PinParts.cs `HxEdge`, `Sr165`; QEMU patches 0003, 0005; esp-part/pins.c. Run: `python -m simora models max31855`
- Open: Adafruit's bme280test reads 100 ms after it starts a measurement that can take 112.8 ms; the C3's cycle counter runs through a software reset on QEMU (docs/limits.md).

### phase-31/04c — done (198f79f)
- On the page for an own project: SPI modules and parts with several connections, a pin for each (`appparts.connections`, `_own_pins`; page `p.pins[role]`, server `wiring.connections`);
  Wi-Fi name, password and served port (`OwnProject._network`); `resolve_parts(..., own=own.now["buses"])`: {bus: {line: pin}}, `None` for the workbench's own boards.
- `OwnProject.ask(p, work)` before `spec(p, spec, net)`; pinscan names MISO of the ESP32 family (`IN_SEL`).
- Mended: checks that build in parallel do the first PlatformIO build alone; Actions input `first` runs chosen first-use jobs only.
- Run: `python3 checks/own_page.py wifi_esp32c6 bluepill`. Next step will use: `simora app --project`, `simora init`, docs/init.md.
- Open: STM32duino's `pulseIn()` answers 0 on pins 8 to 15 (its own mask, docs/lessons.md); the page checks one part with two pins and one SPI memory, the others only by unit test.

### phase-31/04b — done (ccb0d7e)
- simora/pinscan.py (`Scan(board)`: `before`, `finish`, `found`): the pins and buses that an unchanged firmware set up, from the chip's registers (`engine.registers(at, words)` on
  QEMU, Renode and, by its debugger port, esp-emulator). `init.listen(p, board, work, scan)`; `OwnProject.ask`, `i2c`, `found`; `resolve_parts(..., own={bus: (SDA, SCL)})`.
- The page offers those pins first and hangs an I2C module on the firmware's own bus; `simora init` writes the pins into its scenario as a comment.
- Checked: 14 boards against the cores' own pins; Adafruit's BME280 library on the page, with twins, on the ESP32-S3, C6, STM32L476 and nRF52840.
- Next step will use: `found["buses"]["spi2"]` (sck, mosi, miso, cs), `ownUnit` and `pinOptions` in bench.js. Run: `python3 checks/pin_scan.py`
- Open: checks/pin_scan.py is not on Actions; i.MX RT: I2C pads only; a pin like after a reset is not told (docs/limits.md).
