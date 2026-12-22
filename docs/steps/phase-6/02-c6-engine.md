# Phase 6 / 02 — Which engine runs the ESP32-C6

**Goal:** a measured choice between Espressif's QEMU and esp-emulator; written in DECISIONS.md.

Known (2026-12-22): Verino's `timer` example builds for the C6 unchanged and boots on qemu esp-develop-9.2.2-20261109,
then waits for ever in the SAR ADC calibration (`read_cal_channel`); the machine lists no I2C, LEDC, RMT or TWAI device.
Patches 0001 and 0002 conflict with that tag in 5 files; 0003-0009 not judged. esp-emulator's documents claim ADC, Wi-Fi,
BLE and sleep on the C6 and device models over TCP; it has not been run here, and its binary is said to be closed.

**To do**
- Same firmware on both: boot, UART, GPIO, I2C, SPI, ADC, LEDC, RMT, virtual time, stop and set, speed.
- esp-emulator: licence of the binary, exact time control, whether Simora's models fit its TCP interface (T-003, T-004).
- Cost of moving our patches to the new tag and of the missing C6 devices.

**Done when:** a table of measurements and a decision; no claim taken from documents alone.

**Asks the owner:** downloading and running esp-emulator (a prebuilt binary); depending on a closed engine.

**Out of scope:** the C6 in the workbench.
