# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-47/07](steps/phase-47/07-gate.md)
**Report counter:** 2/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-02-phase-47-interim.md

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
| [47/01-samd21-without-verino](steps/phase-47/01-samd21-without-verino.md) | done | e5e030a |
| [47/02-samd21-buses](steps/phase-47/02-samd21-buses.md) | done | ab8a09d |
| [47/03-samd21-signals](steps/phase-47/03-samd21-signals.md) | done | ab8a09d |
| [47/04-samd21-flash-sleep](steps/phase-47/04-samd21-flash-sleep.md) | done | 1090bfe |
| [47/05-verino-samd21](steps/phase-47/05-verino-samd21.md) | done | d089e58 |
| [47/06-samd21-workbench-drivers](steps/phase-47/06-samd21-workbench-drivers.md) | done | 72ee319 |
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

### phase-47/06 — done (72ee319)
- What exists: board `zero` on the page (appboards.py, template zero.cpp, all examples but CAN), `pin_id(pin, board_id)`, `unit()` for `sercom<n>` services; env `zero` with twins in 38 spikes; own page and `pio run -t simulate` on an
  Arduino sketch of the Zero. verino-drivers d579e00: 46 of 47 drivers on the Zero with their twins (`sam` in driver_evidence.py), none open; Verino 62d6d66.
- Found by the matrices: PWM channels were given by the order of begin() (Verino moves pins now); `fault: stuck` never let go; a TM1637 was not seen; the stack of `main` was measured from the RAM's end; the core ran too
  fast for loops that count (samd21.MIPS_PER_MHZ = 2/3, checked by spikes/cpu-clock).
- The tables docs/features.md, pins.md and parts.md come from the gate's full run.
- Run: `python3 checks/task_matrix.py --boards zero`

### phase-47/05 — done (d089e58)
- What exists: Verino ce849c0: src/backends/samd21.cpp, chipdata/microchip, tools/pins_samd21.py, chipdata/boards/zero.yaml, change note 0044; fifteen examples and tests/dac_zero with env `zero` and twins.
- In the model: DMAC ACTIVE and the write-back only when a channel loses the unit, a ninth write to a flash row and a wrong event path are told, `expect: {dac: {pin: PA2}}` (`read_dac` in renode.py).
- Sizes: `timer` 9.6 KB, `weather` 15.0, `rtos` 17.6 KB flash and 9.9 KB RAM. NuMicro shares the time base now (systick48.h); its 30 scenarios ran again.
- Next step will use: board `zero`, buses `sercom3` (I2C, PA22 PA23), `sercom4` (SPI, PB11 PB10 PA12), UART `sercom0` (PA10 PA11), LED PA17; PinId = port * 32 + pin.
- Run: `bash scripts/scenarios.sh` with an example's name

### phase-47/04 — done (1090bfe)
- What exists: spikes/samd21 `last` with the scenarios `save`, `watchdog`, `sleep`, `supply` and their twins; currents of the SAM D21 (chipdata/currents.yaml); asking NVMCTRL for READY lets its time pass (`sys.Pass`).
- Mended for every Renode board: an ELF segment that begins with the file's own header loses it (`without_ram_zeros`), or a software reset took the header for the vector table; a CPU that jumps out of
  the memory ends the run at once with the address (`_lost`) instead of 120 s later.
- The SYSCTRL reset takes BOD33 back to the user row (level 7, 1.675 V), so a detector set higher by the firmware resets the chip once and does not hold it.
- Run: `bash scripts/scenarios.sh samd21`
