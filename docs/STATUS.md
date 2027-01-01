# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-42/05](steps/phase-42/05-gate.md)
**Report counter:** 4/4 (the phase report follows with 42/05) finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2027-01-01-phase-41-phase-end.md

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
| 34 | Nuvoton M031 in depth | done |
| 35 | What the newcomers missed | done |
| 36 | Verino on the NuMicro M031/M032 (T-055) | done |
| 37 | Drivers say what they need (T-057) | done |
| 38 | Shorter builds, fewer gaps | done |
| 39 | Closer to the chip and to own projects | done |
| 40 | Exact times, cheaper restarts | done |
| 41 | The clocks of every board, and what wakes or holds it | done |
| 42 | The supply falls, the clock is stretched | active (gate) |
| 43 | The app that is warned, the bus that is held | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 42 (the gate waits for its full run) and phase 43

| Step | State | Commit |
| --- | --- | --- |
| [42/05-gate](steps/phase-42/05-gate.md) | pending | |
| [43/01-power-warning](steps/phase-43/01-power-warning.md) | done | verino af6e028 |
| [43/02-m031-comparators](steps/phase-43/02-m031-comparators.md) | done | dea0600 |
| [43/03a-held-in-a-transfer](steps/phase-43/03a-held-in-a-transfer.md) | done | e17ae8f |
| [43/03b-held-sda-and-esp32](steps/phase-43/03b-held-sda-and-esp32.md) | done | 07de04a |
| [43/04-example](steps/phase-43/04-example.md) | done | 3f72aa7 |
| [43/05-gate](steps/phase-43/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 42).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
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

### phase-43/04 — done (3f72aa7)
- What exists: example `keeps_count` on 21 boards (simora/appexamples.py; its twin in checks/example_try.py), the tool `supply` (simora/bench.py, agent.py), the check `{supply: 2.3, then: s}` in simora/evals.py, task pulse-meter with its broken app.
- Run: `python3 checks/example_try.py --examples keeps_count --boards esp32c3`; `python3 -m simora eval --selftest --tasks pulse-meter`
- Round 28 (docs/evals/2027-01-01-r28.md): Haiku 4 of 4, pulse-meter among them; the prompt names `vr::power` and the simulator's Wi-Fi.

### phase-43/03b — done (07de04a)
- What exists: QEMU patch 0042 (`Z <unit> <line> <pulses> [<addr> <bytes> <ns>]`), `holds()` with both modes for every I2C unit but the C5's and C6's; spikes/faults `-stuck` and `-halted` on the ESP32 and C3.
- Verino's I2C on the ESP32 family waits 13 or 25 ms for a stretched clock (verino fcb5d57); ESP-IDF's 2 ms ended such reads.
- Run: `python3 -m simora run spikes/faults/sim/scenario-esp32c3-halted.yaml`
- Open: the S3's units share the code but have no scenario of their own; the STM32's TIMEOUTR.

### phase-43/03a — done (e17ae8f)
- What exists: `fault: {rh: {mode: stretching, after_bytes: n, for: 3ms}}`, `Within`/`Room` in I2cHold.cs, `mode_of()` and `text()` in simora/faults.py, `hold_bus(..., within)`; `-halted` pairs on seven boards.
- Run: `python3 -m simora run spikes/faults/sim/scenario-blackpill-halted.yaml`
- Open: stretching with the DMA of an STM32.
