# Phase 47 / 05 — Verino on the SAMD21

**Goal:** Verino's examples run on the Zero.

**To do**
- Change note for a new family, as 0037 for the NuMicro; src/backends/samd21.cpp; pins, I2C, SPI, UART, timer, ADC, PWM, counters, settings, watchdog, sleep, FreeRTOS.
- Pin solver and chipdata/boards/arduino_zero.yaml, each fact with its source. No CAN, no BLE: refused with words.
- Too big for one session: split as phase 36 was (app, buses, signals, settings and sleep).

**Done when:** the examples pass with twins; verino's CI builds the family; sizes are written down.

**Out of scope:** the chip's USB, I2S, touch (PTC), other SAMD21 packages, SAMD51; any comparison with a board.
