# Phase 25 / 01 — The flash of the board, and typing on the console

**Goal:** a firmware built for another flash size starts, and a scenario can type a command as a person does in the serial monitor.

**To do**
- simora/engines/qemu.py `FLASH_SIZE` gives every ESP32-S3 8 MB; an image for 16 MB stops in `spi_flash: Detected size(8192k) smaller`.
  Take the size from the image header (byte 3, high nibble; ESP-IDF "App Image Format"), never less than today's default. esp-emulator: the same, or say what it cannot.
- Step `send: {serial: "text\n"}`: to UART0 of the ESP chips on QEMU, to the console UART on Renode; on esp-emulator if it has an input, else refused by simora/check.py.
- Schema, docs/limits.md, tests; a spike that answers a command, with a twin that gets another one.

**Done when:** a 16 MB image with a partition above 8 MB writes and reads there, and the command spike passes on one board of each engine that can, twins fail.

**Out of scope:** the USB serial unit of the S3 and C3; the workbench's serial input.
