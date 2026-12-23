# Phase 6 / 03a — ESP32-C6: engine adapter

**Needs:** 02 (T-023: esp-emulator is the engine of the C6).

**Goal:** `simora run` runs ESP32-C6 firmware with Simora's device models, like any other board.

**To do**
- simora/engines/espemu.py: clock, console, GPIO in and out, I2C0, GP-SPI2, ADC, LEDC, RMT; board field `buses`.
- The C3's spike scenarios with I2C, SPI, PWM and WS2812 on the C6, each with its twin.
- `scripts/setup.sh esp-emu` and the Actions run fetch the program from Espressif's releases (checksum pinned).

**Done when:** those scenarios pass on the C6 and their twins fail at the same step.

**Out of scope:** pin sensors and UART services (03b), workbench, assistant, Verino's examples (03c), Wi-Fi.

**Result (2026-12-23):** 24 of 24 pairs from 20 spikes behave on the C6; two runs of one firmware gave the same serial
output and the same report but for the wall time. Not compared with a real C6.
