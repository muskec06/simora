# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-34/08](steps/phase-34/08-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-29-phase-34-interim.md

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
| 31 | Bring your own project | done |
| 33 | Nuvoton NuMicro, PlatformIO | done |
| 32 | Installation in one command | done |
| 34 | Nuvoton M031 in depth | active |
| 35 | What the newcomers missed | [planned](steps/phase-35/01-imu-family.md) |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 34

| Step | State | Commit |
| --- | --- | --- |
| [34/01-m031-parts](steps/phase-34/01-m031-parts.md) | done | d2c8ffd |
| [34/02-m031-flash](steps/phase-34/02-m031-flash.md) | done | 6911024 |
| [34/03-m031-sleep](steps/phase-34/03-m031-sleep.md) | done | e9be021 |
| [34/04-m031-uart-modes](steps/phase-34/04-m031-uart-modes.md) | done | 5669e89 |
| [34/05-m031-capture](steps/phase-34/05-m031-capture.md) | done | 0e072b8 |
| [34/06-m031-pdma](steps/phase-34/06-m031-pdma.md) | done | af6b45d |
| [34/07a-m031-usci](steps/phase-34/07-m031-usci.md) UART and SPI master | done | 041b052 |
| [34/07b-m031-usci-i2c](steps/phase-34/07-m031-usci.md) I2C master, only when asked for | pending | |
| [34/08-gate](steps/phase-34/08-gate.md) | active | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 33).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
- `simora init|run|check|live|serve|app|eval|tool|mcp|bom|models|setup|doctor`; 49 device models, 48 twin-checked, none against hardware.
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

### phase-34/07a — done (041b052)
- What exists: Numicro.cs `SimoraNumicroUsci`: FUNMODE chooses UART (4 to 16 bits, parity, flow, RS-485 direction, auto-baud, waking, breaks) or SPI master (4 to 16 bits, own select); PDMA requests 10 to 13; `SimoraNumicroFrame` and `ISimoraNumicroLine` join it with the UARTs.
- Scenario: `usci0`, `usci1` as `board.uart`, as an SPI part's bus, in `uart_wires`, `send: {line}` and as a service's `uart` (GPS tried; no `de`).
- spikes/nuvoton/usci.c with seven twins; nine pairs with Nuvoton's samples. Run: `bash scripts/scenarios.sh nuvoton`
- Next step will use: 34/07b only when asked for (FUNMODE 4 says "not modelled: use I2C0 or I2C1"); 34/08 closes the phase (0.2.0, CHANGELOG, report, phase 35's step files).
- Open: SPI slave and half duplex on the USCI; what nRTS does without its automatic bits is not in the manual (docs/limits.md).

### phase-34/06 — done (af6b45d)
- What exists: `SimoraNumicroPdma` (basic, lists, single, burst, priority, time-out, abort, alignment); requests of UART, SPI, QSPI, ADC (ADPDMA), PWM capture (PDMACAP), timers; notes that name the unit without a channel, a channel without its unit's enable bit, a burst channel on a unit.
- spikes/nuvoton/dma.c: telegrams by time-out and four ADC channels in a ring, five twins; nine samples of the package. Run: `bash scripts/scenarios.sh nuvoton`
- Corrected: FMC checksum is zlib's CRC-32 (inverted at the end); the auto-baud question is settled by figure 6.13-3 (docs/limits.md).
- Next step will use: `sys.Requests[10..13]` for USCI0/1; `sys.Add(bit, reset)`, `sys.Clocked`, `SimoraNumicroUart` and `SimoraNumicroSpi` as patterns.
- Open: PDMA with I2C (I2C_CTL1).

### phase-34/05 — done (0e072b8)
- What exists: `SimoraNumicroTimer` counts events (TMx), captures and resets at edges (TMx_EXT, LIRC), inter-timer trigger; `SimoraNumicroPwm` captures (CAPINEN, CAPCTL with reload, CAPIF, overrun).
- Waves.cs and `drive: {PB5: {hz, duty, pulses}}` on every Renode board (tried on M031, STM32F411, nRF52840: spikes/wave); board `pin_wires: [[PB5, PB4]]` (M031/M032).
- spikes/nuvoton/measure.c on the M031FB0AE: flow, pulse, fan, lirc; Nuvoton's TIMER_CaptureCounter, _EventCounter, _InterTimerTriggerMode, PWM_Capture, BPWM_Capture: nine pairs. Run: `bash scripts/scenarios.sh nuvoton wave`
- Auto-baud (34/04): the manual's figure 6.13-3 says BRD = m / 2^n, so 57485 for 57600 is right by the manual; from 490 kbaud on a failure says how to correct it (docs/limits.md).
- Next step will use: PDMA requests of the timers (CTL bit 8), of PWM capture (0x23C), UART (INTEN 14, 15), SPI, ADC in Numicro.cs; these places say "not modelled" today.
- Open: de-bounce of the timer pins, ACMP capture, brake.
