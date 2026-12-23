# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-6/04b-rfid](steps/phase-6/04b-rfid.md); [6/03](steps/phase-6/03-esp32c6.md) once the owner agrees to esp-emulator (6/02); phase-5/03 as soon as a board is there
**Report counter:** 0/4 finished steps (interim report at 4; phase report at phase end)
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
| [02-c6-engine](steps/phase-6/02-c6-engine.md) | partial | measured; waits for the owner's yes |
| [03-esp32c6](steps/phase-6/03-esp32c6.md) | pending | |
| [04a-i2c-memory](steps/phase-6/04a-i2c-memory.md) (04 split) | done | 79f0af3 |
| [04b-rfid](steps/phase-6/04b-rfid.md) | pending | |
| [04c-touch](steps/phase-6/04c-touch.md) | pending | |
| [04d-motor-driver](steps/phase-6/04d-motor-driver.md) | pending | |
| [05-nrf52840](steps/phase-6/05-nrf52840.md) | pending | |
| [06-stm32-more](steps/phase-6/06-stm32-more.md) | pending | |

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3) and Renode (STM32 F1/F4/F7/G0/L1/L4, i.MX RT1064) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 42 device models, 41 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 45 evaluation tasks (docs/evals/README.md).
- Parity kit for a first board run: parity/README.md, checks/parity.py (dry run only so far).
- Known limits: docs/limits.md. Lessons per engine: docs/lessons.md (grep the headings).

## Waiting (not steps yet)

| Item | Waits for |
| --- | --- |
| 6/02: esp-emulator (closed binary) as the engine of the C6; a new session needs the archive again or access to its releases | owner: yes or no |
| S3-04c: the spikes' `hwcheck.yaml` lists on real boards; EC200U modem run (QIACT after pdpdeact) | owner: boards (Verino A-12) |
| S3-12b: SSL and GNSS of the EG91xN modem family | owner: Quectel's notes (keep them out of the repository) |
| QEMU bug reports in docs/upstream/ | owner files them |
| S2-04 prices, S3-06 accounts, S3-07 launch, T-007 name check | owner: publishing decision |

## Tried and rejected (at most 5 lines)

- Free-running QEMU for live sessions: more CPU than stepped real time (history/phase-3.md, measurements).
- `icount: off` for speed: Simora's run control stops working.

## Handoff notes (last 3)

### phase-6/04a-i2c-memory — done (79f0af3)
- What exists: verino-drivers `eeprom24` (class `Eeprom24`, chips `k24lc256`, `kMb85rc256v`; branch claude/keen-archimedes-d0jabm,
  not on its main yet), simora/i2cmem.py (`I2cMemory`), models eeprom_24lc256 and mb85rc256v, spikes/i2c-memory (six boards)
- Engines: engines/Stm32I2cV2.cs (G0, L4, F7), ImxrtLpi2c.cs and qemu-patches/0011: a device can refuse its address
  everywhere, a write arrives whole; SHT4x's early read is NACKed on G0, L4 and i.MX RT too
- Next step will use: `RegisterDevice.spi_exchange`, spikes/spi as the pattern for an SPI part with twins
- Run: `bash scripts/scenarios.sh i2c-memory i2c-sht4x-early`; Actions: `-f drivers_ref=<verino-drivers branch>`
- Open: the workbench leaves out drivers the clone does not have, so `eeprom24` shows there after the driver merge

### phase-6/02-c6-engine — partial
- What exists: a table of measurements and a recommendation in the step file; nothing installed, no engine changed
- esp-emulator 1.6.0 ran Simora's strict models unchanged on the C6, stops exactly on granted time and repeats exactly
- QEMU 20261109 does not reach the app on the C6; six devices are missing
- Next step will use: `--cosim-tcp`, TimeClaim, EnClaim, I2cClaim, SpiClaim (proto/esp_cosim.proto, Apache-2.0)
- Left: the owner's yes to a closed engine; the decision in DECISIONS.md

### phase-6/01-driver-matrix — done (2d697a4)
- What exists: checks/driver_evidence.py (`record-all [spike]`, `matrix`, `family()`), checks/driver_gaps.yaml (reasons),
  "also" boards in spikes/*/sim/run.json; 38 drivers on Xtensa, RISC-V, F4 and two more STM32 families, but ws2812
- Engine faults found: F103 pins ignored open drain (PinParts.cs `WatchMode`); the S3's cores stayed at 40 MHz, so
  busy-waits ran four times long (qemu-patches/0010; docs/upstream/espressif-qemu-s3-cpu-clock.md)
- Workbench: without an I2C part a small chip's I2C pins are free (a keypad fits the ESP32-C3)
- Run: `python3 checks/driver_evidence.py matrix`; next step will use: simora/engines/qemu.py, qemu-build.sh
- 366 of 366 pairs passed in Actions at c14abb4. Open: ws2812 has no STM32 backend (candidate for 6/04)
