# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-50/04](steps/phase-50/04-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-02-phase-49-phase-end.md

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
| 46 | The firmware comes first (T-060) | done; 04, a CubeMX project, is deferred until the owner has one |
| 47 | Microchip SAMD21, Arduino Zero (T-062) | done |
| 48 | Evidence on every ESP32, the i.MX RT's line times | done |
| 49 | The i.MX RT's pads, refused bytes, parts read too early | done |
| 50 | A DHT's old value, the USCI's refused byte, the i.MX RT's UART with DMA | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 50 — Old answers, the i.MX RT's DMA

| Step | State | Commit |
| --- | --- | --- |
| [50/01-dht-old-value](steps/phase-50/01-dht-old-value.md) | done | 7f6d2ef |
| [50/02-usci-refused-byte](steps/phase-50/02-usci-refused-byte.md) | done | 6d2faf2 |
| [50/03-imxrt-uart-dma](steps/phase-50/03-imxrt-uart-dma.md) | done | 18fe132 |
| [50/04-gate](steps/phase-50/04-gate.md) | pending | |

Deferred: [46/04, a CubeMX project](steps/phase-46/04-a-cubemx-project.md).

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 49). States: pending · partial · done · skipped · deferred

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

### phase-50/03 — done (18fe132)
- What exists: simora/engines/ImxrtEdma.cs (`SimoraImxrtEdma`, `SimoraImxrtDmaMux`), the LPUART's `TxAsk` and `RxAsk`, IMXRT_UART_DMA in renode.py; `SimoraImxrtAnalog` in ImxrtRegs.cs (PLL registers in place of Renode's flip-flops).
- spikes/uart-dma-imxrt: Zephyr's uart_tx() and uart_rx_enable() as they are; 96 bytes at 9600 baud: 97.92 ms until the DMA is done (the formula); twin with a wrong DMAMUX source, told in the hint.
- Found: Zephyr on the RT read a UART clock of 0 Hz and ran at 1.25 Mbaud.
- Next step will use: 50/04, the gate; connect further units with `<unit>: Ask -> dmamux@<source>`.
- Run: `python -m simora run spikes/uart-dma-imxrt/sim/scenario-mimxrt1064_evk.yaml`
- All 134 scenarios of the board ran again with the new models. Open: the reset value of CCM_CSCDR1 is from memory; requests of SPI, I2C and ADC.

### phase-50/01 and 02 — done (7f6d2ef and the commit of this line)
- What exists: models/dht.py `early` (the age of an answer that is not the value of now; in a failed step's hint and the report's `early_reads`), `told` with `timing: warn` over 10 s; spikes/dht-old on the ESP32-C3, C5 and the BlackPill.
- "room answered with what it measured 12.0 s before, not with the value of now: ... the second of two reads, 2 s apart, brings the value".
- Done ahead of 49/04, whose full run (53291312159, sha 5cda4e5) does not have it: a run of `gpio-dht dht-old idf-pins libraries` before main.
- 50/02: spikes/nuvoton refused.c (`refused`, `refused-blind`): the USCI ends a write with NACKIF where the part refuses a byte; Numicro.cs was right as it stood.
- Next step will use: 50/03, ImxrtLpuart.cs and the DMAMUX of the i.MX RT.
- Run: `python -m simora run spikes/dht-old/sim/scenario-esp32c3-fail.yaml`

### phase-49/04 — partial (the commit of this line)
- What exists: version 0.16.0, report docs/reports/2027-01-02-phase-49-phase-end.md; parts.md, features.md and pins.md came out as they were.
- Full run 53291312159 (5cda4e5): 1457 scenario pairs, 33 of 34 jobs green; the page job's hints failed there and again in 53304557081 (`blink_knob`, `servo_knob`): a real fault.
- Found: a closed page holds its place (4 on the server) until its engine has stopped; a page opened meanwhile was refused and stayed empty. `Limits.place()` (serve.py) waits for it. 8 pages, 4 at a time: 4 refused before, 0 now.
- Left: the page job with the mend; then main.
- Next step will use: the full run of phase 50 (53307955061, c4ebc54).
