# Phase 25 — older handoff notes

### phase-25/01 — done (dd7d30e)
- `flash_size` (simora/engines/qemu.py): the flash is as large as the image header asks for, up to 16 MB, on QEMU and esp-emulator.
- Step `send: {serial: "text\n"}`: `type(bytes)` of every engine, to the console UART.
- spikes/console on ESP32-S3, C6 (partition above 8 MB) and STM32G0. Run: `bash scripts/scenarios.sh console`
- Next step will use: a spike of our own with a sampling and a computing task; `board: {icount: n}`.
