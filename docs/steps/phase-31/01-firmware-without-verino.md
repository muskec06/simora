# Phase 31 / 01 — Firmware that does not use Verino

**Goal:** an app written with ESP-IDF, STM32Cube or Arduino alone, with PlatformIO's default settings, starts in Simora and answers a button.

**Known from a trial on 2026-12-27** (a button on a pin, a line on the UART; PlatformIO's defaults):
- pass: STM32Cube on the BlackPill, ESP-IDF on the ESP32-C3, Arduino on the ESP32 and the BlackPill.
- fail: Arduino on the ESP32-C3 and the ESP32-S3. The boards' default is `flash_mode = qio`: "Failed to set QIE bit", then `esp_flash` init fails and the chip restarts
  for ever. With `board_build.flash_mode = dio` the C3 passes. The flash model in QEMU (m25p80) does not take the status write that sets QIE.

**To do**
- The flash model takes the quad-enable bit as the real part does (its data sheet; ESP-IDF's bootloader table names the commands), so QIO firmware starts unchanged.
- spikes/own: the four kinds of project with no line of Verino, on every chip family of the workbench that the framework supports, with twins; in the full run.
- What cannot work is said with its name before the run: a firmware that starts Wi-Fi or BLE on QEMU (docs/network.md has the way that does), Zephyr and Rust: one
  trial each on a chip the tools support here, or the claim in docs/PROJECT.md goes.

**Done when:** spikes/own passes with its twins, and docs/PROJECT.md and docs/limits.md say what was tried.

**Out of scope:** buses and drivers (02), starting from a folder (03).
