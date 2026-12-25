# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-25/06-gate](steps/phase-25/06-gate.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-25-phase-25-interim.md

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
| 25 | A whole firmware with real signals | active |
| 26 | Signals, updates and flash life for the workbench | 01 done |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 25 — A whole firmware with real signals

| Step | State | Commit |
| --- | --- | --- |
| [01-flash-size-and-console](steps/phase-25/01-flash-size-and-console.md) | done | dd7d30e |
| [02-two-cores-in-time](steps/phase-25/02-two-cores-in-time.md) | done | 9589dcb |
| [03-iis3dwb-and-signals](steps/phase-25/03-iis3dwb-and-signals.md) | done | ce84156 |
| [04-analog-signals](steps/phase-25/04-analog-signals.md) | done | 5a61864 |
| [05-whole-firmware](steps/phase-25/05-whole-firmware.md) | done | caf0959 |
| [06-gate](steps/phase-25/06-gate.md) | pending |  |

## Phase 26 — Signals, updates and flash life for the workbench

| Step | State | Commit |
| --- | --- | --- |
| [01-signals-in-the-workbench](steps/phase-26/01-signals-in-the-workbench.md) | done | 9e44e1a |
| [02-flash-life-from-bytes](steps/phase-26/02-flash-life-from-bytes.md) | pending |  |
| [03-updates-in-the-workbench](steps/phase-26/03-updates-in-the-workbench.md) | pending |  |
| [04-held-out-tasks](steps/phase-26/04-held-out-tasks.md) | pending |  |
| [05-gate](steps/phase-26/05-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 24).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 49 device models, 48 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 56 evaluation tasks (docs/evals/README.md).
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

### phase-26/01 — done (9e44e1a)
- simora/livefeed.py `LiveSession.feed(part, signal, input, pin)`; message `signal` (docs/live-protocol.md), assistant and MCP tool `follow_signal`; page: the "∿" button
  beside a slider (web/page/js/follow.js): tone, noise, a CSV recording. The check of a scenario refuses the same things. Meter and capture show the signal.
- A client's recording comes as text; a file name is refused, it would read the server's files.
- ESP32-C3 and F411: 400 to 2000 mV read for 1.2 V ± 0.8 V; goes on after a power cut and after the engine was on disk.
- Run: `python3 checks/web_page.py signal_c3 signal_f411`
- Open: a saved project keeps no inputs, so no signal either.

### phase-25/05 — done (caf0959)
- The private firmware runs with its real drivers on models/iis3dwb and a signal on the ADC pin (session only, nothing kept here): learns, quiet on the healthy signal
  (more than 150 windows a channel, 0 alarms), tells each fault about 5 s after it began.
- Sensor unplugged and back, power cut, 4 cuts at a flash erase, crash, hang ended by its watchdog, console commands: all handled, nothing learned was lost.
- Both of its programs, vibration alone and with the current. INT1 of the model wakes a firmware for the first time: 128 words a read, 256 without the line. No fault of Simora found, so no new spike.
- Learning takes days there: a copy with another profile file (short learning) was built, its source unchanged. 1 s of wall time per virtual second.
- Next step will use: a full Actions run. Open: an ADC rate 1.7 % above the asked one (docs/lessons.md), told to the owner.

### phase-25/04 — done (5a61864)
- `analog: {GPIO1: {offset: 1.5, sine: {amp: 1, hz: 50}}}` in volts, or a file: `engine.follow(pin, signal, since)` on QEMU (patch 0023) and Renode (AnalogSignal.cs).
- spikes/analog-signal on ESP32-S3, ESP32, C3, F411, F103, L476, RT1064, nRF52840: 51.2 kHz, 1000 mV at 50 Hz and 300 mV at 150 Hz as set. esp-emulator: refused by the check.
- Run: `bash scripts/scenarios.sh analog-signal`. Verino's stream lost samples after 256 on the ESP32 family: fixed there.
- Next step will use: `analog` for the current channel, models/iis3dwb for the vibration.
- Open: the S3 and C3 give 52083 Hz for 51200 asked (docs/lessons.md); the firmware of 25/05 asks for that rate.
