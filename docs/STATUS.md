# Status

Each session does the first "pending" or "partial" step in the table below. Rules: CLAUDE.md → "Session routine".

**Next step:** [phase-37/04](steps/phase-37/04-run-what-changed.md)
**Report counter:** 3/4 finished steps since the last report (interim report at 4; phase report at phase end)
**Last report:** docs/reports/2026-12-30-phase-36-phase-end.md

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
| 37 | Drivers say what they need (T-057) | active |
| 7 | Product (accounts, plans, launch) | deferred (T-014) |

## Now: phase 37

| Step | State | Commit |
| --- | --- | --- |
| [37/01-driver-needs](steps/phase-37/01-driver-needs.md) | done | c9fafba |
| [37/02-pins-from-drivers](steps/phase-37/02-pins-from-drivers.md) | done | d1f4ee1 |
| [37/03-one-app-every-chip](steps/phase-37/03-one-app-every-chip.md) | done | f545a75 |
| [37/04-run-what-changed](steps/phase-37/04-run-what-changed.md) | pending | |
| [37/05-gate](steps/phase-37/05-gate.md) | pending | |

## Phase 5 — Hardware parity

| Step | State | Commit |
| --- | --- | --- |
| [01-workbench-rest](steps/phase-5/01-workbench-rest.md) | done | 7095c01 |
| [02-parity-kit](steps/phase-5/02-parity-kit.md) | done | 96ef452 |
| [03-first-boards](steps/phase-5/03-first-boards.md) | deferred | waits for boards |

Older steps: docs/history/phase-<N>.md (6, 8 to 36).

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

### phase-37/03 — done (verino f545a75)
- What exists: verino examples/button, sleep, settings without a chip `#if` (boards/<board>/pins.h, `vr::restart()`); `one_app` (row APP-1) in tools/design_check.py; tests/short_names; change note 0040.
- Measured: 31 scenario pairs on every board the three have; 7 images of button and sleep are the same bytes as before; `using namespace vr;` builds for F411, ESP32, M032 and the host.
- Next step will use: scripts/scenarios.sh (names of examples and spikes), checks/verino_examples.py, the `uses` of the drivers' manifests.
- Run: `python3 ../verino/tools/design_check.py | tail -2`
- Decision: the rule is code in design_check.py, not in docs/design (the design session's); five network examples are its exception by name.
- Open: the pin solver keeps a Nucleo's B1 for the board, so those pins.h are written by hand.

### phase-37/02 — done (verino d1f4ee1)
- What exists: verino tools/pins_devices.py (`expand`, `set_up`), `with_devices` in tools/pins.py, change note 0039; simora tests/test_driver_pins.py (what the page wires = what the driver takes).
- Measured: five devices without a pin list solve on ESP32, F411, nRF52840, RT1064 and M032 (Verino 271 tests); the copied set-up lines compile for ESP32, F411, nRF52840 and M032.
- Next step will use: `devices:` + `drivers:` in verino.yaml; the constants are `<DEVICE>_<PIN>`, `I2C_MAIN`, `SPI_MAIN`, `UART_<DEVICE>`.
- Run: `VERINO_DRIVERS=../verino-drivers python3 ../verino/tools/pins.py solve <verino.yaml> --out pins.h`
- Decision: optional pins come only when the device asks (`optional: [reset]`); a UART has its device's name; the driver's object itself is not written, only which constants it takes.
- Open: a driver is still named twice, in `drivers:` (fetch) and `devices:` (question in 0039); `pio run -t pins` runs on the ESP32 family only, elsewhere pins.py by hand.

### phase-37/01 — done (verino c9fafba, verino-drivers 2ebe3cd)
- What exists: verino tools/drivers.py (`needs`, `uses_of`, `constructor_pins`, `check_needs`, `PIN_ROLES`), change note 0038; `uses` in 48 manifests, `pins` in 19, both in index.json.
- Measured: `check` is green on 48 drivers; every rule has a test that breaks it (Verino 256 tests, 17 new).
- Next step will use: `pin_of(value)` gives `{"role", "optional"}` of a manifest's pin; index.json carries `pins`, `platforms`, `requires`; `solve` in tools/pins.py.
- Run: `python3 ../verino/tools/drivers.py check ../verino-drivers`
- Decision: the names are compared with the constructor's, not only their number; xpt2046's `penirq` (a `vr::Pin*` of the caller) counts as an optional pin.
- Open: vl53l0x shows `arduino` without `i2c`: its bus goes through `Wire`, `bus` names it.
