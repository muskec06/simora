# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-8/04-stm32-more-units](steps/phase-8/04-stm32-more-units.md) (full run open), then 04b; phase-5/03 as soon as a board is there
**Report counter:** 3/4 finished steps (interim report at 4; phase report at phase end)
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
| [02-rt1064-pads](steps/phase-8/02-rt1064-pads.md) | done | 8ca2169 |
| [03-nrf52840-psel](steps/phase-8/03-nrf52840-psel.md) | done | 2524284 |
| [04-stm32-more-units](steps/phase-8/04-stm32-more-units.md) | partial | 7b0714a |
| [04b-stm32f767-setup](steps/phase-8/04b-stm32f767-setup.md) | pending | |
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

### phase-8/04-stm32-more-units — partial (7b0714a)
- What exists: ClockGate.cs (`stm32gen.clock_gates`), UartPins.cs (in front of the console and the service UARTs), `AnalogPins` on both
  ADC models (`stm32gen.analog_pins`), `Renode._strict_stm32`; chip-setup stages GPIO, ADC, UART, PWM and a hibernated pair;
  `absent` for pwm expectations; `compile_models` before scenarios.sh runs several engines.
- Measured first: all but PWM passed before, on six lines.
- Next step will use: `_strict_stm32(chip, platform, uarts)`; the F767 has a hand-written platform and is step 04b.
- Run: `bash scripts/scenarios.sh chip-setup`.
- Left: the full set on this commit (Actions run 51407357955), then main.

### phase-8/03-nrf52840-psel — done (2524284)
- What exists: `Strict`, `Lacks()` and the GPIO direction check in NrfSerial.cs, `Strict` in NrfUart.cs, chip-setup on the nRF52840.
- Measured first: ENABLE and PSEL.SCL/SCK were already enforced; only SCK's GPIO direction got through. TWIM and UARTE pins are not
  checked in GPIO, as Nordic demands those settings only while the unit is off.
- Next step will use: chip-setup's `NO_SCL()`-style macros (one block per family) and `Renode.setup_faults()`.
- Run: `bash scripts/scenarios.sh chip-setup`.
- Full set: Actions run 51398028694, every pair ok.

### phase-8/02-rt1064-pads — done (8ca2169)
- What exists: `simora/imxrtgen.py` (`bus_needs("lpi2c1")`), ImxrtRegs.cs (IOMUXC and CCGR read back), chipdata/nxp, chip-setup on
  the RT1064. Verino note 0026: `pad_route()` in mcuxpresso.cpp, tables in mcuxpresso_pads.h.
- Next step will use: `needs(bus, bridge)` in renode.py (one branch per family), ChipSetup.cs.
- Run: `bash scripts/scenarios.sh chip-setup`; all 27 RT1064 pairs ran here, today's firmware without pads failed first.
- Open: LPUART, PWM, CAN, ADC and GPIO pads are written by Verino but not checked by Simora; the clock tree is assumed.
