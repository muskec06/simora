# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-31/04](steps/phase-31/04-own-project-in-the-workbench.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-28-phase-31-interim.md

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
| [04-own-project-in-the-workbench](steps/phase-31/04-own-project-in-the-workbench.md) | pending |  |
| [05-first-user](steps/phase-31/05-first-user.md) | pending |  |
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

### phase-31/03 — done (98453d8)
- `simora init [folder | file.elf]` (simora/init.py: `find`, `listen`, `own_lines`, `board_of`, `nearest`; docs/init.md): PlatformIO, ESP-IDF, CubeMX folders or an ELF file with `--board`;
  the console UART and the first line come from a short run, both files are run before it ends, none is overwritten, a missing chip is named with the nearest.
- Mended: Renode with a space in a folder's name (renode.py `link_folder`), QEMU and esp-emulator from `idf.py build`'s own folder (qemu.py `idf_files`).
- Next step will use: `find(path, env, board, say)` and `listen(p, board, work)`. Run: `python3 checks/init_projects.py --spikes own-idf`
- Open: CubeMX was tried with a hand-written .ioc and ST's HAL built by PlatformIO, not with a project that CubeMX itself wrote.

### phase-31/02c — done (a02e90c)
- docs/drivers.md has a third table: one Arduino sketch (spikes/own-arduino, boards and twins from its gen.py) on eight STM32 boards, the ESP32, S3, C3, C5, C6 and the
  nRF52840: Wire, SPI, Serial1, analogRead, analogWrite, and Adafruit's BME280 and SSD1306 libraries as PlatformIO's registry has them. Not there, by name: GAPS in the check.
- Mended: engines/Dwt.cs (the cycle counter), QEMU patch 0032 (the ESP32's high-speed LEDC group), Stm32I2c.cs (ADDR falls after SR1 and SR2 only), the nRF52840's PWM with four channels on one pin, the BME280's soft reset
  (keeps the scenario's inputs), the I2C clock limit (edges counted), services on USART1 beside a console on LPUART1 (check.py `service_uart`).
- Next step will use: spikes/own and spikes/own-arduino as folders a user brings. Run: `bash scripts/scenarios.sh own-arduino`
- Open: Arduino's SPI and analogWrite on the nRF52840 need `pinMode` lines (data sheet; docs/limits.md); whether a chip works without them only a board can say.

### phase-31/02b — done (3ea9154)
- docs/drivers.md has a second table: ESP-IDF 6.1.1's `i2c_master`, `spi_master`, `uart`, `esp_adc` and `ledc` on the ESP32, S3, C3 (QEMU), C5 and C6 (esp-emulator), waiting, by
  interrupt and by DMA. App spikes/own-idf/src/main.c, scenarios and twins from its gen.py; `python3 checks/vendor_drivers.py own-idf` makes that table alone.
- Mended: QEMU patch 0031 (LEDC fades and their end, the ESP32's SPI interrupt, I2C's BUS_BUSY at END); espemu.py judges once, at the first transfer, who drives a chip select.
- Next step will use: SETS in checks/vendor_drivers.py (rows per bus). Run: `bash scripts/scenarios.sh own-idf`
- Open: the S3's eFuse has no ADC calibration (docs/limits.md, with the message); to mend it changes the raw codes of every S3 scenario.
