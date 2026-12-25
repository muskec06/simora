# Phase 22 / 02 — The same radio for the ESP32, S3 and C3

**Goal:** a scenario may run the product's own Wi-Fi build of these chips on esp-emulator (`engine: esp-emu, machine: esp32c3`), next to QEMU.

**To do**
- Pins, ADC channels and boot offsets of the three chips in the adapter; what each needs beyond the C6.
- Verino's MQTT, HTTP and BLE examples with twins in their product build.
- The same small spike (I2C, SPI, GPIO, PWM) on both engines: do they agree?

**Done when:** each chip either has its pairs or a line in docs/limits.md with the reason.

**Out of scope:** replacing QEMU as the default of these chips in the workbench.
