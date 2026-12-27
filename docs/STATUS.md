# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-30/01](steps/phase-30/01-code-that-never-ran.md)
**Report counter:** 0/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-27-phase-29-phase-end.md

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
| 30 | Code that never ran | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 30 — Code that never ran

| Step | State | Commit |
| --- | --- | --- |
| [01-code-that-never-ran](steps/phase-30/01-code-that-never-ran.md) | pending |  |
| [02-lines](steps/phase-30/02-lines.md) | pending |  |
| [03-in-the-workbench](steps/phase-30/03-in-the-workbench.md) | pending |  |
| [04-gate](steps/phase-30/04-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 29).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 49 device models, 48 twin-checked, none against hardware.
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

### phase-29/05 — done (742cb0f)
- Full run 52085078218 on 548e1d0, every job green: 876 of 876 pairs, 539 part tasks, 337 features, 1804 pin checks, 20 stress runs. The generated documents did not change.
- First time on Actions: sleep_pace, stack_depth, heap_loss, the page cases memory_c3 and memory_f411; all pass. The job's log hid the lines of stack_depth and heap_loss; ci.yml shows them now.
- vibration/esp32s3 passed; the single failure of the run before stays unexplained.
- Next step will use: QEMU `-d in_asm -D <file>` (`SIMORA_QEMU_ARGS` tries it by hand) and Renode's `TranslationCPU.SetHookAtBlockBegin`, a peripheral loaded as PowerTime.cs is; numbers in the step file.
- Decision: T-047, phase 30.

### phase-29/04 — done (0b98f16)
- QEMU patch 0029: while the RTC models sleep, `simora_cpus_sleep()` (system/cpus.c) keeps every CPU still and -icount moves on to the wake-up. Device seconds a second in
  battery_logger: ESP32-C3 0.31 → 12.2, ESP32 0.57 → 14.5 (waiting with vr::delay_ms: 7.7 and 5.3), S3 8.5. `power_time` agrees with the old engine within 1.3 ms in 8 s.
- 49 scenario pairs pass unchanged. checks/sleep_pace.py (light, deep, waiting, a twin that computes) runs in the full run's `page` job.
- Run: `python3 checks/sleep_pace.py --boards esp32c3`
- Next step will use: the full Actions run; it builds the engines anew and has three checks that never ran there (sleep_pace, stack_depth, heap_loss).
- Open: the start after a deep sleep: 0.35 s of the ESP32 take about 1.8 s of computer time.

### phase-29/03 — done (0990593)
- simora/livememory.py: message `memory` (stacks, heap) about once a device second, at most 5 % of the time; notes, each once: a stack with less than 256 bytes left, one that ran over,
  a heap that keeps growing (seen over 30 s and again over twice as long). Page: a line under the build's own (`memoryLine`, bench.js).
- `stacks.narrow(stacks)` has the words; assistant and MCP action `memory`; `simora stress` finds `stack` (warning) and `overflow` (fail) after each trial; evaluation check `stacks: {min_left}`.
- Page cases memory_c3 and memory_f411 with twins, task restarts-when-warm (selftest 2/2). No false note in the examples on the ESP32-C3.
- `main` of i.MX RT and nRF52840 ends at the static data or heap now, no longer at the linker's reserve
  (`__StackLimit`, 1 KB on the RT1064): three W5500 examples would have got a false note.
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium memory_c3 memory_f411`
- Next step will use: patch files in simora/engines/qemu-patches (the RTC models), checks/net_pace.py as the pattern.
