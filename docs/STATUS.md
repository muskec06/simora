# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-51/01b](steps/phase-51/01b-nxp-drivers-per-unit.md)
**Report counter:** 0/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-02-phase-50-phase-end.md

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
| 50 | A DHT's old value, the USCI's refused byte, the i.MX RT's UART with DMA | done |
| 51 | The makers' own code on the models: NXP's SDK, libopencm3 | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 51 — The makers' own code on the models

| Step | State | Commit |
| --- | --- | --- |
| [51/01-nxp-sdk-alone](steps/phase-51/01-nxp-sdk-alone.md) | partial | 669e33d |
| [51/01b-nxp-drivers-per-unit](steps/phase-51/01b-nxp-drivers-per-unit.md) | partial | the commit of this line |
| [51/01c-rt-spi-gpt-srtc](steps/phase-51/01c-rt-spi-gpt-srtc.md) | pending | |
| [51/02-imxrt-spi-dma](steps/phase-51/02-imxrt-spi-dma.md) | pending | |
| [51/03-libopencm3](steps/phase-51/03-libopencm3.md) | pending | |
| [51/04-gate](steps/phase-51/04-gate.md) | pending | |

Deferred: [46/04, a CubeMX project](steps/phase-46/04-a-cubemx-project.md).

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 50). States: pending · partial · done · skipped · deferred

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

### phase-51/01b — partial (the commit of this line)
- What exists: spikes/nxp-sdk/units.c: NXP's drivers for ADC, FlexPWM, FlexCAN, WDOG1 and LPI2C, each run when its name comes over the UART; `units-wrong` has one mistake in each (five pairs).
- Mended: ImxrtFlexCan.cs (64 buffers, any sends; individual masks), ImxrtFlexPwm.cs (signed counts, polarity), ImxrtAdc.cs (calibration, ADTRG), ImxrtWdog.cs (WRSR, SRS).
- Next step will use: 51/01c, SPI with PCS, GPT2, SNVS (`spi`, `gpt`, `srtc` in units.c are there and fail).
- Run: `bash scripts/scenarios.sh nxp-sdk`
- Left: the board's other scenarios with the changed models.

### phase-51/01 — partial (669e33d)
- What exists: spikes/nxp-sdk (NXP's drivers alone: clocks, UART, I2C, PIT, GPIO), `SimoraImxrtCcm` in ImxrtRegs.cs: SysTick, the cycle counter and the PIT follow the clock tree the firmware sets; `systick_hz` and `pit_hz` win.
- Found: STOP is command 2 of LPI2C's MTDR; Simora's model and Verino's backend both had 3, so on a board Verino's I2C could not have ended a transfer. Both mended (Verino change note 0046).
- Next step will use: 01b, NXP's drivers against the other units.
- Run: `bash scripts/scenarios.sh nxp-sdk`
- Left: the board's scenarios with Verino's mend (7bfc587, on its main): run 53319015247.

### phase-50/04 — done (the commit of this line)
- What exists: version 0.17.0, report docs/reports/2027-01-02-phase-50-phase-end.md.
- Full run 53307955061 (c4ebc54): 34 of 34 jobs green, 1462 scenario pairs; the page job also with the workbench's mend (53312604123, 9d850c8 = main).
- Next step will use: 51/01b.
