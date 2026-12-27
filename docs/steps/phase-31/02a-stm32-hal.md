# Phase 31 / 02a — Buses through ST's HAL

**Goal:** the models hold when an STM32 firmware talks through STM32Cube's HAL and not through Verino, whose use of the peripherals is the only one tested so far.

**To do**
- spikes/own-stm32/src/hal.c on the eight boards of that spike: an EEPROM on I2C, a flash on SPI, the console's UART, two ADC pins and a PWM, each polled, by interrupt
  and by DMA, as CubeMX's code does it.
- Each gap: mended in the engine or the model, or written in docs/limits.md with the message the user sees.
- checks/vendor_drivers.py makes the table docs/drivers.md from the runs.

**Done when:** every row of the table passes on every board, its scenario has a twin that fails, and the scenarios that these models serve are still green.

**Out of scope:** 02b, 02c; the slave modes, SMBus, injected conversions, the second ADC.
