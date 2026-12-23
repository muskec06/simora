# Phase 6 / 02 — Which engine runs the ESP32-C6

**Goal:** a measured choice between Espressif's QEMU and esp-emulator; written in DECISIONS.md.

Known (2026-12-22): Verino's `timer` example builds for the C6 unchanged and boots on qemu esp-develop-9.2.2-20261109,
then waits for ever in the SAR ADC calibration (`read_cal_channel`); the machine lists no I2C, LEDC, RMT or TWAI device.
Patches 0001 and 0002 conflict with that tag in 5 files; 0003-0009 not judged. esp-emulator's documents claim ADC, Wi-Fi,
BLE and sleep on the C6 and device models over TCP; it has not been run here, and its binary is said to be closed.

**Measured 2026-12-23, QEMU esp-develop-9.2.2-20261109**
- Our ten patches in order: 0007 and 0010 apply whole; every reject is in four files, esp_gdma.c (1 hunk), esp32_spi.c
  (1), esp32_gpio.c and esp32_gpio.h (reworked there, so about 1100 of our lines have to be carried over by hand).
- The C6 machine has UART, GPIO, GP-SPI, GDMA, timers, eFuse, crypto. It has no I2C, ADC, LEDC, RMT, PCNT or TWAI; for
  the S3 the like (GP-SPI, RMT, LEDC, ADC) took about 1100 lines of patch.

**Read, not run: esp-emulator** (repository at 4e3f2e0, Apache-2.0, but without the emulator's source)
- A separate process (T-003). A TCP device answers I2C and SPI transactions while the firmware waits, and drives pins
  and voltages at a named nanosecond: Simora's models could answer it (T-004).
- `TimeClaim`/`TimeGrant`: the chip runs only as far as granted; with a network attached a run is not repeatable.
- C6 table: I2C, SPI, ADC, LEDC, RMT, PCNT, TWAI, Wi-Fi, BLE and sleep "work". It also lists the S3, C5, H2 and P4.
- The binary's own licence is not stated in the repository; the release archive has to be looked at.
- The binary did not download here: release files are closed to the session (403), only git reads are served.

**Left:** the same firmware on both; the decision.

**To do**
- Same firmware on both: boot, UART, GPIO, I2C, SPI, ADC, LEDC, RMT, virtual time, stop and set, speed.
- esp-emulator: licence of the binary, exact time control, whether Simora's models fit its TCP interface (T-003, T-004).
- Cost of moving our patches to the new tag and of the missing C6 devices.

**Done when:** a table of measurements and a decision; no claim taken from documents alone.

**Asks the owner:** downloading and running esp-emulator (a prebuilt binary); depending on a closed engine.

**Out of scope:** the C6 in the workbench.
