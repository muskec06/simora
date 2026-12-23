# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-8/02-rt1064-pads](steps/phase-8/02-rt1064-pads.md); phase-5/03 as soon as a board is there
**Report counter:** 0/4 finished steps (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-23-phase-6-phase-end.md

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
| [02-rt1064-pads](steps/phase-8/02-rt1064-pads.md) | pending | |
| [03-nrf52840-psel](steps/phase-8/03-nrf52840-psel.md) | pending | |
| [04-stm32-more-units](steps/phase-8/04-stm32-more-units.md) | pending | |
| [05-esp32-pins](steps/phase-8/05-esp32-pins.md) | pending | |
| [06-loose-ends](steps/phase-8/06-loose-ends.md) | pending | |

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

### phase-8/01-stm32-bus-setup — done (941dc3c)
- What exists: `simora/engines/ChipSetup.cs` (`Missing(needs)`), `Needs(bus, text)` on SocketI2C.cs and SocketSPI.cs,
  `stm32gen.bus_needs(chip, bus)`, `Renode.setup_faults()` (the hint), Stm32F1Afio.cs, spike chip-setup (six lines).
- Next step will use: the needs format `label:addr,mask,value&...|...;...` (header of ChipSetup.cs).
- Run: `bash scripts/scenarios.sh chip-setup`; full set in Actions run 51382214087: 538 of 538 pairs.
- Decision: T-025 (on by default, `lenient: true` turns it off).
- Open: the docs/models.md header is not covered by a test; `models --markdown` prints the table only.

### phase-6/07-drivers-g4-c0 — done (a07c81f)
- What exists: `nucleo_g474re` and `nucleo_c071rb` in 24 bus spikes and 10 checklists; evidence for 41 of 42 drivers on both (not
  ws2812: ESP32 only) on verino-drivers' main (d92c161); Verino's pin solver hands out ADC1 inputs only (586015a)
- Next step will use: `python3 checks/driver_evidence.py matrix`
- Run: `bash scripts/scenarios.sh accel rfid`
- Open: full set on Actions: 532 of 532 pairs ok (run 51358439484); net_time on the ESP32-C3 failed once before, cause not found

### phase-6/06c-imxrt1064-workbench — done (65e01ca)
- What exists: board `mimxrt1064_evk` (appboards.py), template, simora/engines/ImxrtAdc.cs (`SimoraImxrtAdc`), spikes/imxrt-pads; on
  Verino's main (0fca9d6): tools/pins_imxrt.py, board and pad data, W5500 for `vr::net`
- Next step will use: the `l476` scenario pairs and `driver_evidence.py record-all --board`, as in 05f
- Run: `bash scripts/scenarios.sh imxrt-pads`
- Decision: step 07 added (drivers on G4 and C0): the phase's goal is every driver on every family
- Open: Verino does not write the pad multiplexer, so a real EVK needs that first (Verino C-65); no CAN on this workbench board
