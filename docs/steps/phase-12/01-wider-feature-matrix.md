# Phase 12 / 01 — The rest of Verino in the feature matrix

**Goal:** docs/features.md shows every header of Verino, not only counting, analog stream, settings, watchdog and sleep.

**To do**
- checks/feature_matrix.py: add verino_rtos (task, queue, mutex, signal), verino_can, verino_modbus, verino_fs, verino_mqtt and verino_web
  (over a W5500 where the chip has no network of its own), UART receive at 115200, a DAC or PWM voltage. Each with a twin that must fail.
- Run it on every board; list what fails and what is refused.

**Done when:** the table has a row for each header, and each gap is a line in docs/limits.md or a step of this phase.

**Out of scope:** BLE and ESP-NOW (no radio in any engine), fixing the gaps.
