# Phase 31 / 02 — Buses through the vendors' own drivers

**Goal:** the models hold when the firmware does not talk through Verino, whose use of the peripherals is the only one tested so far.

**To do**
- A sensor on I2C and a part on SPI, a UART, an ADC pin and a PWM through: STM32 HAL polled, by interrupt and by DMA; ESP-IDF's `i2c_master`, `spi_master`, `uart`,
  `adc_oneshot`, `ledc`; Arduino's Wire, SPI, Serial1, analogRead, analogWrite. The app is the same in all three, the scenario too.
- Well-known Arduino libraries unchanged (from PlatformIO's registry, downloaded at build time, licences looked at): one sensor, one display.
- Each gap: mended in the engine or the model, or written in docs/limits.md with the message the user sees.

**Done when:** a table (driver × chip) made from the runs is in docs/, and every row passes with its twin or is refused by name.

**Out of scope:** Wi-Fi and BLE drivers, USB.
