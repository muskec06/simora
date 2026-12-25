# Phase 24 / 02 — An update that does not finish

**Goal:** the update over the air on the ESP32 family survives what happens in the field.

**To do**
- Verino's OTA example, scenarios: power off in the download and in the restart, link lost, a cut-off image, a changed byte, a new version that hangs before it
  marks itself valid (the bootloader goes back).
- Twin of each: a firmware that marks itself valid at once, and stays broken.

**Done when:** pairs on the ESP32, S3 and C3 (QEMU) and the C6 (esp-emulator, where a power cut is possible).

**Out of scope:** signed images and secure boot; an update path for STM32.
