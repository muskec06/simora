# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-8/06-loose-ends](steps/phase-8/06-loose-ends.md); phase-5/03 as soon as a board is there
**Report counter:** 1/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-23-phase-8-interim.md

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 | Spike: engines chosen | done |
| 1 | Core: formats, runner, report | done |
| 2 | Engines, buses, services | done |
| 3 | Workbench, assistant, modem | done; the rest is under "Waiting" |
| 4 | Consolidation | done |
| 5 | Hardware parity | 03 waits for boards |
| 6 | MCU and driver range | done |
| 8 | Strict chip setup, loose ends | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Phase 6 steps: docs/history/phase-6.md.

## Phase 8 — Strict chip setup, loose ends (T-025)

| Step | State | Commit |
| --- | --- | --- |
| [01-stm32-bus-setup](steps/phase-8/01-stm32-bus-setup.md) | done | 941dc3c |
| [02-rt1064-pads](steps/phase-8/02-rt1064-pads.md) | done | 8ca2169 |
| [03-nrf52840-psel](steps/phase-8/03-nrf52840-psel.md) | done | 2524284 |
| [04-stm32-more-units](steps/phase-8/04-stm32-more-units.md) | done | 7b0714a |
| [04b-stm32f767-setup](steps/phase-8/04b-stm32f767-setup.md) | done | 981c60e |
| [05-esp32-pins](steps/phase-8/05-esp32-pins.md) | done | 2291507 |
| [06-loose-ends](steps/phase-8/06-loose-ends.md) | partial | d199fc5 |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 C0/F1/F4/F7/G0/G4/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 45 device models, 44 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 51 evaluation tasks (docs/evals/README.md).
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

### phase-8/06-loose-ends — partial (d199fc5)
- net_time: SNTP's random wait can put its line in the slice of the line before; `new: false` (verino 259f70e). gpio-dht: the driver released
  the line with interrupts on; fixed (verino-drivers fe449dc), 9 of 1000 reads failed, now 0.
- What exists: 24 more F767 pairs, hc165, keypad, tca9548a and tm1637 on the L476 and F767; `keep_exti`, F7 USARTs in Stm32F4Dma.cs;
  `models_ready` (renode.py) for servers; the driver matrix asks for the C6, L4, F7 and nRF52840 too.
- Run: `python3 checks/driver_evidence.py matrix`
- Left: full set (Actions run 51435474011), phase-end report.

### phase-8/05-esp32-pins — done (2291507)
- What exists: QEMU patch 0012 (`esp32_gpio_lacks`), `Qemu.setup_faults()`, chip-setup on the ESP32, S3 and C3; `lenient: true` turns it off.
- Measured first: I2C and SPI worked with SCL, SDA, SCK or MOSI on no pin, GPIO34 could be driven; HSPI's own chip select did not work.
- Forgiven still: I2C without pull-ups (docs/limits.md, with what is not checked).
- Run: `bash scripts/scenarios.sh chip-setup`. Full set: Actions run 51423864077, 545 pairs, 0 failed.

### phase-8/04b-stm32f767-setup — done (981c60e)
- What exists: chipdata/stm32/STM32F767ZI.json, `stm32gen.HAND_CHIPS` (hand-written platform → chip data for its setup checks),
  env nucleo_f767zi in chip-setup. The hand-written platform stays; `chips()` lists generated ones only.
- Measured first: with the checks off all six mistakes pass on the F767 (I2C, SPI, GPIO, UART); PWM routing was right.
- Next step will use: nothing from here; 05 is QEMU.
- Run: `bash scripts/scenarios.sh chip-setup i2c-env spi-thermo net_mqtt` (the four F767 pairs ran here).
- Open: the F767 platform has no ADC model, so no analog pin check.
