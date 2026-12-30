# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-36/05](steps/phase-36/05-numicro-drivers.md)
**Report counter:** 1/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-30-phase-36-interim.md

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
| 36 | Verino on the NuMicro M031/M032 (T-055) | active |
| 37 | Drivers say what they need ([steps](steps/phase-37/01-driver-needs.md), T-057) | planned |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 36

| Step | State | Commit |
| --- | --- | --- |
| [36/01-numicro-first-app](steps/phase-36/01-numicro-first-app.md) | done | 55e5d64 |
| [36/02-numicro-buses](steps/phase-36/02-numicro-buses.md) | done | 9e67b61 |
| [36/03a-numicro-signals](steps/phase-36/03a-numicro-signals.md) | done | 46b3cf7 |
| [36/03b-numicro-settings-sleep](steps/phase-36/03b-numicro-settings-sleep.md) | done | 2f875d0 |
| [36/04-numicro-workbench](steps/phase-36/04-numicro-workbench.md) | done | 7db45a2 |
| [36/05-numicro-drivers](steps/phase-36/05-numicro-drivers.md) | pending | |
| [36/06-gate](steps/phase-36/06-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 35).

States: pending · partial · done · skipped · deferred

## What exists (one line each; `python3 scripts/map.py` for the modules)

- Engines: QEMU (ESP32, S3, C3), esp-emulator (C5, C6; Wi-Fi and BLE of the whole family) and Renode (STM32 C0/F1/F4/F7/G0/G4/H7/L1/L4, i.MX RT1064, nRF52840, Nuvoton M031/M032) with exact virtual time.
- `simora init|run|check|live|serve|app|eval|tool|mcp|bom|models|setup|doctor`; 52 device models, 51 twin-checked, none against hardware.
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

### phase-36/04 — done (7db45a2)
- What exists: verino 3fc9032: `tools/pins_numicro.py` (`solve`); simora: `numaker_m032se` in `BOARDS` and `BOARD_PINS`, web/templates/numaker_m032se.cpp, `WatchNumicro` in PinParts.cs; `OWN_BOARDS` is gone.
- Measured: 11 examples with twins, the W5500 dashboard in the page only, 13 features (CAN and BLE refused in words), 26 tasks, 68 pin checks; rows in docs/features.md, parts.md, pins.md.
- Next step will use: gpio-dht, gpio-ds18b20, gpio-scale and gpio-sonar already have their pairs on the M032SE (`[env:numaker_m032se]` in each platformio.ini as pattern).
- Run: `python3 checks/task_matrix.py --boards numaker_m032se --tasks responsive-probe`
- Decision: a project's zip says that the board is programmed with Nuvoton's own tool: the PlatformIO platform has no upload.
- Open: a 1-Wire part did not see an open-drain pin of the M032 (fixed, docs/lessons.md); `platforms` of those four drivers is for 36/05.

### phase-36/03b — done (2f875d0)
- What exists: verino 2320b18: `vr::Settings` (`numicro_flash()`, a wait loop in RAM), `vr::watchdog`, `vr::sleep` (`idle()`, `lirc_hz()`), FreeRTOS (M0 port) in src/backends/numicro.cpp; pairs on the M032SE for settings, watchdog, sleep, rtos, spikes/power-cut, settings-stress and the new time-kept.
- Measured: after 96 erased pages and seven sleeps `millis()` is off by less than 1 ms, also with the 38.4 kHz oscillator 12 % too fast; flash settings 11.5, watchdog 8.8, sleep 10.7, rtos 17.1 KB (9.4 of 16 KB RAM).
- Next step will use: verino chipdata/boards/numaker_m032se.yaml and src/backends/numicro_pins.h for the pin solver; `OWN_BOARDS` and `BOARDS` in simora/appboards.py; 16 KB of RAM is the limit for apps with tasks.
- Run: `python3 -m simora run spikes/time-kept/sim/scenario-m032se.yaml` (after `pio run -e numaker_m032se` there)
- Decision: the watchdog takes the next longer of its nine intervals (1 s asked gives 1.7 s), never a shorter one; deep sleep is Power-down mode and a restart.
- Open: rows of docs/features.md come with 36/04; CAN is refused in words, the chip has none.

### phase-36/03a — done (46b3cf7)
- What exists: verino 69731b2: `AnalogIn`, `AnalogStream` (timer, ADC, PDMA channel 0), `Pwm` (PWM0/1), `Counter`/`Encoder` (soft_counter.h) in src/backends/numicro.cpp; pairs on the M032SE for analog, stream, knob, spikes/pwm-hz, stream-start.
- Measured: 20 000 samples/s; two PWM pins of one counter move together with `set_hz`; flash analog 10.0, stream 9.3, knob 10.3 KB.
- Next step will use: `device_id()` in numicro.cpp as pattern for the flash controller (ISP); the settings, watchdog and sleep parts of nrf52.cpp; third_party/freertos needs a port for the M0.
- Run: `python3 -m simora run ../verino/examples/analog/sim/scenario-m032se.yaml` (after `pio run -e numaker_m032se` there)
- Decision: 36/03 split into 03a and 03b; BPWM stays unused; counters by interrupt, because the timers count on their own pins only.
- Open: millivolts assume an AVDD of 3.3 V (the band-gap channel is not modelled).
