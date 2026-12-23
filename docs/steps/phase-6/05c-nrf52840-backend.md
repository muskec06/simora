# Phase 6 / 05c — nRF52840: Verino backend

**Goal:** Verino drivers run unchanged on an nRF52840 board. Needs the owner's word for a push to verino.

**To do**
- First: how PlatformIO builds it (MDK from Nordic's source, no Arduino core linked); one page change note in verino.
- Backend: GPIO, UART, I2C, SPI, timer, sleep, settings, watchdog. Bus spikes with twins on Simora.

**Done when:** the bus spikes pass on the new board and their twins fail.

**Out of scope:** BLE, USB console, ADC and PWM (05d).
