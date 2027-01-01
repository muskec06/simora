# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-42/05](steps/phase-42/05-gate.md)
**Report counter:** 4/4 (the phase reports follow with the gates) finished steps since the last report (interim report at 4; phase report at phase end)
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
| 42 | The supply falls, the clock is stretched | active (gate) |
| 43 | The app that is warned, the bus that is held | active (gate) |
| 44 | A byte takes its time | active (gate) |
| 45 | The console over USB | active (gate) |
| 46 | The firmware comes first (T-060) | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: one full Actions run closes the phases 42 to 45; then phase 46 (T-060)

| Step | State | Commit |
| --- | --- | --- |
| [42/05-gate](steps/phase-42/05-gate.md), [43/05-gate](steps/phase-43/05-gate.md), [44/05-gate](steps/phase-44/05-gate.md) | pending | |
| [45/01-usb-console](steps/phase-45/01-usb-console.md) | done | 71f8629 |
| [45/02-usb-cable-on-the-page](steps/phase-45/02-usb-cable-on-the-page.md) | done | 59b8316 |
| [45/03-objects-made-late](steps/phase-45/03-objects-made-late.md) | done | 66eab9b |
| [45/04-usb-console-of-the-stm32](steps/phase-45/04-usb-console-of-the-stm32.md) | done | 66eab9b |
| [45/05-usb-with-a-packet-memory](steps/phase-45/05-usb-with-a-packet-memory.md) | done | ee8207f |
| [45/06-a-second-usb-driver](steps/phase-45/06-a-second-usb-driver.md) | done | ee8207f |
| [45/07-usb-console-c5-c6](steps/phase-45/07-usb-console-c5-c6.md) | done | bb51e13 |
| [45/08-gate](steps/phase-45/08-gate.md) | pending | |
| [46/01-timing-in-the-workbench](steps/phase-46/01-timing-in-the-workbench.md) | done | 8ab0851 |
| 46: [02 margins](steps/phase-46/02-margins-in-scenarios.md), [03 libraries](steps/phase-46/03-known-libraries.md), [04 CubeMX](steps/phase-46/04-a-cubemx-project.md), [05 gate](steps/phase-46/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 44).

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

### phase-46/01 — done (8ab0851)
- What exists: `board.timing: strict|warn`; `RegisterDevice.too_early(until, what, real)` and `told` (simora/model.py), asked in 17 models; report `too_early`; live message `timing`; the switch in the head of Events.
- Next step will use: a new model asks `too_early()` only where a right driver never comes; busy bits and an EEPROM's silence stay true.
- Run: `python3 checks/web_page.py early_f411 early_c3`
- Decision: T-061. Open: a DS18B20 read too early is not told (the engine plays it).

### phase-45/07 — done (bb51e13)
- What exists: `uart: usb` on the C5 and C6 (simora/engines/espemu.py); spikes/usb-console-idf esp32c6.
- Found: the full run of e6bd736 had 3 red jobs of 33, all from narrow times (signal_c3, gpio-sonar, gpio-scale, lora).
- Found by the full run of 9ac4a7d (28 of 33 green): all 5 red jobs were one real fault, a restart of an STM32F4 read as a power-on; mended, a new full run judges.
- Left: verino's two commits (8e31095, f85690d) go to its main when Simora's main has `de` and `baud`.

### phase-45/04 to 06 — done (66eab9b, ee8207f)
- What exists: simora/engines/UsbComputer.cs (the computer on the cable), Stm32Otg.cs (F4, L476), Stm32UsbFs.cs (F1, L432, G4, G0B1, C071), `usb_unit()` in simora/stm32gen.py, `SimoraClockTree.Usb`; spikes/usb-console-stm32, usb-tinyusb.
- Next step will use: `uart: usb` and the step `usb` on these chips; `simora init` finds the console itself.
- Run: `python3 -m simora run spikes/usb-console-stm32/sim/scenario-bluepill.yaml`; `python3 checks/own_page.py usb_blackpill`
- Found: PlatformIO's Nucleo-F446RE variant gives USB 180 MHz, so no USB on that board.
- Open: CubeMX's CDC not tried; F7 and H7 without the unit.
