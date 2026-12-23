# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-6/03c-esp32c6-workbench](steps/phase-6/03c-esp32c6-workbench.md); phase-5/03 as soon as a board is there
**Report counter:** 3/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-23-phase-6-interim.md

## Phases

| Phase | Name | State |
| --- | --- | --- |
| 0 | Spike: engines chosen | done |
| 1 | Core: formats, runner, report | done |
| 2 | Engines, buses, services | done |
| 3 | Workbench, assistant, modem | done; the rest is under "Waiting" |
| 4 | Consolidation | done |
| 5 | Hardware parity | 03 waits for boards |
| 6 | MCU and driver range | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

## Phase 6 — MCU and driver range

| Step | State | Commit |
| --- | --- | --- |
| [01-driver-matrix](steps/phase-6/01-driver-matrix.md) | done | 2d697a4 |
| [02-c6-engine](steps/phase-6/02-c6-engine.md) | done | b2178bc |
| [03a-esp32c6-engine](steps/phase-6/03a-esp32c6-engine.md) (03 split) | done | 582ee05 |
| [03b-esp32c6-pins](steps/phase-6/03b-esp32c6-pins.md) | done | 767c45a |
| [03c-esp32c6-workbench](steps/phase-6/03c-esp32c6-workbench.md) | pending | |
| [04a-i2c-memory](steps/phase-6/04a-i2c-memory.md) (04 split) | done | 79f0af3 |
| [04b-rfid](steps/phase-6/04b-rfid.md) | pending | |
| [04c-touch](steps/phase-6/04c-touch.md) | pending | |
| [04d-motor-driver](steps/phase-6/04d-motor-driver.md) | pending | |
| [05-nrf52840](steps/phase-6/05-nrf52840.md) | pending | |
| [06-stm32-more](steps/phase-6/06-stm32-more.md) | pending | |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 F1/F4/F7/G0/L1/L4, i.MX RT1064) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 42 device models, 41 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 45 evaluation tasks (docs/evals/README.md).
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

### phase-6/03b-esp32c6-pins — done (767c45a)
- What exists: simora/engines/esp-part/pins.c → pins.wasm (`sh simora/engines/esp-part/build.sh`, needs clang), run by
  the emulator as a part; `EspEmu.arm_wave|arm_echo|arm_onewire`, `_tell_part`, `_serve_uart`; `board.buses.uart1: {tx, rx}`
- 5 pairs on the C6: gpio-dht (2), gpio-ds18b20, gpio-sonar, cellular; tests/test_esp_part.py runs the module in Node
- Next step will use: pins.c modes (a letter per sensor in `part_on_input`), `pin_sensors(board)`
- Run: `bash scripts/scenarios.sh gpio-dht gpio-ds18b20 gpio-sonar cellular`
- Decision: HX711 and 74HC165 are refused on the C6 (docs/limits.md); keypad, multiplexer, TM1637 moved to 03c
- Open: gpio-dht/scenario-esp32s3 (QEMU, not touched here) failed once locally, the DHT22 read at 2.1 s gave "none"; 24 repeats passed, cause unknown

### phase-6/03a-esp32c6-engine — done (582ee05)
- What exists: simora/engines/espemu.py (`EspEmu`, `claims()`), board fields `engine: esp-emu`, `machine: esp32c6`,
  `buses` (pads per bus), tests/test_espemu.py, scenario-esp32c6*.yaml in 20 spikes (24 pairs), env `esp32c6` in the build base
- Next step will use: `EspEmu._events`, `_drive_at(pin, level, chip_ns)`; the `arm_*` methods of engines/qemu.py
- Run: `bash scripts/setup.sh esp-emu`, then `bash scripts/scenarios.sh spi ws2812 i2c-memory`
- Decision: `buses` is required where parts are: the emulator finds a part by its pads, so wrong pins fail as on a board
- Open: Verino's examples have no C6 env (push to verino needs the owner's word)

### phase-6/04a-i2c-memory — done (79f0af3)
- What exists: verino-drivers `eeprom24` (class `Eeprom24`, chips `k24lc256`, `kMb85rc256v`; on its main since 4ba7181), simora/i2cmem.py (`I2cMemory`), models eeprom_24lc256 and mb85rc256v, spikes/i2c-memory (six boards)
- Engines: engines/Stm32I2cV2.cs (G0, L4, F7), ImxrtLpi2c.cs and qemu-patches/0011: a device can refuse its address
  everywhere, a write arrives whole; SHT4x's early read is NACKed on G0, L4 and i.MX RT too
- Next step will use: `RegisterDevice.spi_exchange`, spikes/spi as the pattern for an SPI part with twins
- Run: `bash scripts/scenarios.sh i2c-memory i2c-sht4x-early`
