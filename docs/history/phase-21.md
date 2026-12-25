# Phase 21 — Precise inputs, storage, battery, one more chip

| Step | State | Commit |
| --- | --- | --- |
| [01-precision-inputs](../steps/phase-21/01-precision-inputs.md) | done | c454ef5 |
| [02-flash-and-battery](../steps/phase-21/02-flash-and-battery.md) | done | c454ef5 |
| [03-esp32c5](../steps/phase-21/03-esp32c5.md) | done | 8be9758 |
| [04-gate](../steps/phase-21/04-gate.md) | done | acac50c |

Actions run 51728187359 (1308c01). Report: ../reports/2026-12-25-phase-21-phase-end.md

### phase-21/03 and phase-20/04 — done (8be9758)
- 20/04: full run 51716412569 green at the first attempt, 696 pairs. 21/03: ESP32-C5 on esp-emulator (`GPIOS`, `ADC1` in simora/engines/espemu.py), board
  `esp32c5` in the workbench, spikes with twins, 35 drivers with their part failing.
- CAN on the C5 and C6 (`services.can` + `board: {buses: {can0: {tx, rx}}}`; `CanOut`, `_serve_can` in espemu.py); Verino's can example has both boards.
- Verino and verino-drivers 9.0.0 of PlatformIO's espressif32 for every ESP32 chip (their change note 0032): two versions on one machine break builds.
- Next step will use: a full Actions run; docs/parts.md, features.md and pins.md from its logs. Run: `python3 checks/task_matrix.py --boards esp32c5`

### phase-21/01 and 02 — done (c454ef5)
- What exists: models max31865, ads1220, max17048 (strict timing); w25q32 0.2.0 is busy for the data sheet's maximum times. Drivers of the same names (`w25q`)
  in verino-drivers 5909696, each with a native test and evidence on 13 boards.
- spikes/data-logger (all four, 13 boards, twins), spikes/driver-faults now 35 drivers on five boards, tasks freezer-log and battery-scale.
- `simora check` refuses a YAML key that is there twice (PyYAML keeps the last without a word).
- Next step will use: PlatformIO espressif32 9.0.0 (ESP32-C5), Verino 59a7961 (its pins and board).
- Run: `bash scripts/scenarios.sh data-logger driver-faults`
