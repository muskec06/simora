# Phase 8 / 01 — STM32: a bus needs its pins and its clock

**Goal:** firmware that forgets a pin's alternate function or a unit's clock fails in Simora as it would on the chip.

**To do**
- Measure what works today although the chip is not set up (spike `chip-setup`, six STM32 lines).
- Pins, alternate functions, F1 remaps and clock enable bits of I2C and SPI from stm32-data; the bridges ask before a transfer.
- The failing step says what is missing. `lenient: true` turns the check off.

**Done when:** the spike passes on F4, F1, G0, C0, L4, G4 with twins; the full set is green (no false alarms).

**Out of scope:** UART, PWM, ADC; the F767 platform file; GPIO port clocks.
