# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-47/02](steps/phase-47/02-samd21-buses.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-02-phase-46-interim.md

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
| 42 to 45 | The supply falls, clocks stretched and buses held, a byte takes its time, the console over USB | done |
| 46 | The firmware comes first (T-060) | its gate is left |
| 47 | Microchip SAMD21, Arduino Zero (T-062): [steps](steps/phase-47/01-samd21-without-verino.md) | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 47 — Microchip SAMD21 (T-062)

| Step | State | Commit |
| --- | --- | --- |
| [47/01-samd21-without-verino](steps/phase-47/01-samd21-without-verino.md) | done | COMMIT |
| [47/02-samd21-buses](steps/phase-47/02-samd21-buses.md) | pending | |
| [47/03-samd21-signals](steps/phase-47/03-samd21-signals.md) | pending | |
| [47/04-samd21-flash-sleep](steps/phase-47/04-samd21-flash-sleep.md) | pending | |
| [47/05-verino-samd21](steps/phase-47/05-verino-samd21.md) | pending | |
| [47/06-samd21-workbench-drivers](steps/phase-47/06-samd21-workbench-drivers.md) | pending | |
| [47/07-gate](steps/phase-47/07-gate.md) | pending | |

## Phase 46 — The firmware comes first (T-060)

01 to 03f are done (docs/history/phase-46.md). [04, a CubeMX project](steps/phase-46/04-a-cubemx-project.md) is deferred until the owner has one; [05, the gate](steps/phase-46/05-gate.md), is pending.

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 46). States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032, SAM D21) with exact virtual time.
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

### phase-47/01 — done (COMMIT)
- What exists: platform `samd21:ATSAMD21G18A` (E, G and J packages): simora/samd21.py (`generate`, `part`, `signals`, `setup`), simora/engines/Samd21.cs (clocks, ports, EIC, NVMCTRL, sleep) with Samd21Sercom.cs (UART, SPI, I2C) and Samd21Timers.cs (WDT, RTC), one text through `model_file()`; spikes/samd21.
- Units are `sercom0` to `sercom5` in `board.uart`, `parts[].bus` and `services.*.uart`; pins PA0 to PB31. `self.own` in renode.py: a model that checks its pins and clocks itself (also Nuvoton's).
- Decision: Microchip's device headers stay out of the repository (their licence binds them to its chips); the model and the pin table come from the data sheet (Atmel-42181G).
- Not in it: TC and TCC (47/03). Renode's own atsamd21 platform is not used: no clocks, no pin multiplexer, no SPI or I2C.
- Next step will use: `SimoraSamSercom` (I2C and SPI are written, not run yet), `sys.Requests` (DMA triggers by number) for a DMAC.
- Run: `bash scripts/scenarios.sh samd21`

### phase-46/03f — done (ed0470f)
- What exists: spikes/idf-{lib,sensors,pins,spi,lvgl,net} (36 components of Espressif's registry; spikes/libraries/components.py writes all but main.c), spikes/idf-wires (ESP32, S3, C3), a second table in docs/libraries.md.
- Mended: RMT receive and levels at their true times, SPI phases of odd bits and dummy clocks, CS_KEEP_ACTIVE (patch 0049: simora_rmt_rx.h, `esp32_spi_header`, `esp32_gpio_cs`, `tz_warp_hold`); SHT3x periodic mode; ILI9341 reset.
- Not in it: espressif/mpu6050 does not build with ESP-IDF 6.1; esp-modbus has an LGPL file.
- Next step will use: nothing of this; 04 takes a CubeMX project, best one of the user's own.
- Run: `bash scripts/scenarios.sh idf-wires idf-pins`
- Open: RMT carrier, glitch filter and DMA.

### phase-46/03e — done (b68d8e7)
- What exists: `pulled_up()` in hw/gpio/esp32_gpio.c (patch 0048), simora/engines/Pulls.cs (`Watch`, `Drive`, `Told`), spikes/pulls (nine boards), Bounce2 and Encoder in spikes/libraries.
- Mended beside it: an nRF52840 session written to disk loads again (NrfPower.cs); `_watching` in simora/engines/renode.py sets a model's hooks again after it.
- Run locally: all 315 QEMU scenarios that were built, 130 of Renode with inputs; the full run on Actions is the judge.
- Next step will use: nothing of this; 03f takes ESP-IDF components from Espressif's registry (does the network let them in?).
- Open: pulls on the i.MX RT; on the C5 and C6 an undriven input always reads 1.
