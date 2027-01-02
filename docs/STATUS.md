# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-48/03](steps/phase-48/03-gate.md)
**Report counter:** 2/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-02-phase-47-phase-end.md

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
| 48 | Evidence on every ESP32, the i.MX RT's line times | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 48 — Evidence everywhere

| Step | State | Commit |
| --- | --- | --- |
| [48/01-evidence-everywhere](steps/phase-48/01-evidence-everywhere.md) | done | cd4a5aa |
| [48/02-imxrt-line-time](steps/phase-48/02-imxrt-line-time.md) | done | a716c25 |
| [48/03-gate](steps/phase-48/03-gate.md) | pending | |

Deferred: [46/04, a CubeMX project](steps/phase-46/04-a-cubemx-project.md).

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 47). States: pending · partial · done · skipped · deferred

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

### phase-49/01 to 03 — done (fd827db, 4c90d07, aacc81d)
- What exists: pulls of the i.MX RT's pads (Pulls.cs, ImxrtGpio.cs `Directed`; spikes/pulls on the RT and the Zero); a byte refused in the middle of a write in ImxrtLpi2c.cs, NrfSerial.cs, Numicro.cs (spikes/refused-byte, 5 boards);
  "the DS18B20 was read 402 ms after the start of a conversion that takes 750 ms" on QEMU (patch 0050), Renode and esp-emulator, in strict and `timing: warn` runs (spikes/ds18b20-early).
- Mended: a DS18B20's reset during its conversion was not seen on Renode (-0.06 C instead of 85).
- QEMU has a new archive (d8fd0e19da6d); the USCI's path for a refused byte has no scenario of its own.
- Run: `python -m simora run spikes/ds18b20-early/sim/scenario-esp32c3-fail.yaml`
- Next step will use: 49/04, the gate.

### phase-48/02 — done (537e746, a716c25)
- What exists: simora/engines/ImxrtLpuart.cs (a byte's time both ways, FIFO of 4, overrun, idle), `cscdr1` in ImxrtRegs.cs; `de: GPIO1_IO10` and `baud` of services on the RT, in the workbench's Modbus meter too; spikes/uart-time-imxrt.
- Measured: 96 bytes at 9600 baud take 100.03 ms (formula 100), write() returns after 97.95 (97.92). All 130 scenarios of the board ran again.
- Found in Verino (mended, e64287d, note 0045): the console never set its rate and ran at 1.25 Mbaud.
- Run: `python -m simora run spikes/uart-time-imxrt/sim/scenario-mimxrt1064.yaml`
- Open: DMA requests of the LPUART, RTS and CTS; CCM_CSCDR1's reset value is from memory.

### phase-48/01 — done (117f041, cd4a5aa)
- What exists: 47 drivers with evidence on the S3 and 45 on the C5 (hc165 and hx711 are too fast for esp-emulator, driver_gaps.yaml); families `s3` and `c5` in checks/driver_evidence.py; verino-drivers main.
- driver_evidence.py: a backend of another chip no longer makes an Espressif firmware old.
- docs/parts.md: the tasks on the three modules run in Actions; the table comes from the gate's full run.
- Run: `python3 checks/driver_evidence.py matrix`
