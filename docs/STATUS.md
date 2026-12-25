# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-20/04-gate](steps/phase-20/04-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-25-phase-19-phase-end.md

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
| 20 | The same failures on the ESP32 family | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 20 — The same failures on the ESP32 family

| Step | State | Commit |
| --- | --- | --- |
| [01-driver-faults](steps/phase-20/01-driver-faults.md) | done | 753276a |
| [02-clock-wrap](steps/phase-20/02-clock-wrap.md) | done | 753276a |
| [03-random-ram](steps/phase-20/03-random-ram.md) | done | 753276a |
| [04-gate](steps/phase-20/04-gate.md) | active |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C6) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 45 device models, 44 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 53 evaluation tasks (docs/evals/README.md).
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

### phase-20/01, 02, 03 — done (753276a)
- 01: spikes/driver-faults on the ESP32, S3, C3 and C6 with twins; 31 drivers behave as on the BlackPill (docs/driver-faults.md). It found that Verino took
  only 8 I2C addresses on a bus of the ESP32 family (fixed, Verino's CHANGELOG).
- 02: `clock:` and `SIMORA_CLOCK` on the ESP32, S3 and C3 (QEMU patch 0015, `timer_start_ms` of simora/engines/qemu.py); also a restart sets millis() to 0.
- 03: random RAM there too (patch 0016). The C6 has neither (docs/limits.md): it would take a breakpoint through esp-emulator's GDB port.
- Checked across the turn: 98 of 106 pairs; the 8 are scenarios that count on the first `vr::Every` (5), one slow network run (passes alone), two builds.
- Next step will use: a full Actions run (the engines are built anew). Run: `bash scripts/scenarios.sh cold-start long-run driver-faults`

### phase-19/04-gate — done (e4f2c71)
- Full run 51691221337 (1b8e52c): 25 of 25 jobs, 682 pairs. The run before (51680096717) had one red pair, a bug in the esp-emulator adapter:
  half a message was taken for a closed socket (espemu.py `_read_whole`, test in tests/test_espemu.py).
- The CI log now names the error of a run that ends in "error" (checks/verino_examples.py).
- Next step will use: checks/driver_faults.py, spikes/driver-faults (BlackPill only today).

### phase-19/02-verino-wrap and 03-random-ram — done (a954092)
- Verino d4dca9d: the wall clock fell back by 49.7 days without a sync (now src/backends/wall_clock.h, native test); DHCP leases over 40 days are renewed.
  Every other comparison of times in Verino and verino-drivers is a difference already.
- Checked with SIMORA_CLOCK on Renode boards: 36 pairs of examples, 131 of driver spikes (the key does nothing on the ESP32 family yet).
- What exists: simora/engines/RamFill.cs, on by default on Renode boards (`board: {ram: zero}` turns it off), spikes/cold-start with twins.
- Rule: a variable in RAM without a start value is random after power-up; Verino clears its own `VR_KEEP`.
- Next step will use: a full Actions run, the first with random RAM. Run: `bash scripts/scenarios.sh cold-start`
