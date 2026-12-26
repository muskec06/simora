# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-28/04](steps/phase-28/04-gate.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-26-phase-27-phase-end.md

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
| 28 | How long the battery lasts | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Phase 28 — How long the battery lasts

| Step | State | Commit |
| --- | --- | --- |
| [01-time-asleep](steps/phase-28/01-time-asleep.md) | done | 3c439bf |
| [02-current-and-battery](steps/phase-28/02-current-and-battery.md) | done | 642b6de |
| [03-battery-in-the-workbench](steps/phase-28/03-battery-in-the-workbench.md) | done | 495ac91 |
| [04-gate](steps/phase-28/04-gate.md) | pending |  |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8, 9, 10, 11, 12, 13, 14, 15, 16 to 27).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840) with exact virtual time.
- `simora run|check|live|serve|app|eval|tool|mcp|bom|models`; 49 device models, 48 twin-checked, none against hardware.
- Workbench with assistant and visual parts; LTE modem model (docs/modem.md); 68 evaluation tasks (docs/evals/README.md).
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

### phase-28/03 — done (495ac91)
- simora/livebattery.py: every live session sends `battery` once a device second (simora/battery.py from 2 s on; `{"t": "battery"}` starts the average again). Page: tab
  "Battery" (js/battery.js) with the average, the life for a capacity, the shares, and a word when the chip waits awake. Boards without numbers say why.
- Assistant and MCP action `battery` (`Bench.tool_battery(seconds, mah)`); evaluation checks `battery: {max_ma}` and `screen: {model}, is: true`; tasks battery-half and battery-left-on.
- Example battery_logger (19 boards): measures every 5 s, sleeps, a button wakes it. ESP32-C3 and Nucleo L476RG: page case and its twin (it waits awake) pass; ten boards by example_try.
- Next step will use: the full Actions run (it has the two page cases and the example on all its boards now).
- Run: `python3 checks/web_page.py --chrome /opt/pw-browsers/chromium battery_c3 battery_l476`
- Open: Verino's SSD1306 driver has no on/off; the example writes the command itself.

### phase-28/02 — done (642b6de)
- simora/battery.py `Battery.report(...)` → report `battery`: `average_ma`, `days`, `shares` (largest first), `not_known`, `source`. Scenario key
  `battery: {mah: 2400, days: 200, average_ma: {min, max}, from: 1s, mhz: 80}`; a failure names what costs most. An estimate from data sheets, never a measurement.
- simora/chipdata/currents.yaml: 14 chips, table and page beside each number. Parts: `current:` in models/*.yaml and `draws()` in ten models; `RegisterDevice.now` adds up what they draw.
- spikes/battery: four rhythms within 5 % of the formula; twins: no sleep, no deep sleep, sensor in normal mode, display left on.
- Next step will use: `Battery(want, board, since)`, `.attach(models)`, `.slice(...)` after each slice, `.report(...)` at any time.
- Run: `bash scripts/scenarios.sh battery`
- Open: parts without a number (AHT20, SCD4x, TFTs, W5500, ...) say "not known".

### phase-28/01 — done (3c439bf)
- simora/powertime.py `PowerTime.summary(engine, vt)`: seconds of `run`, `idle`, `light`, `deep` (and `radio` on QEMU with a network), in the report as `power_time`; scenario key
  `power_time: {light: {min: 24, max: 26}}` in percent of the run. Survives a power cut and a snapshot. esp-emulator does not tell it: refused by the check.
- Engines: `power_time()` in renode.py (PowerTime.cs: STOP and STANDBY from the core, running from executed instructions) and qemu.py (patch 0028).
- spikes/power-time: a known rhythm on nine boards, each state within 1.3 percentage points of its formula on the STM32s and nRF52840; on the ESP32s the start takes up to 0.4 s more.
- Next step will use: `report["power_time"]`; the states' currents per chip belong in a table with data sheet pages.
- Run: `bash scripts/scenarios.sh power-time`
