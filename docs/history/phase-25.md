# Phase 25 — older handoff notes

### phase-25/02 — done (9589dcb)
- Cause: QEMU's SYSTIMER, not the scheduler: both ticks of the S3 at once. Patch 0022-systimer-period.patch; draft in docs/upstream/espressif-qemu-systimer-period.md.
- spikes/two-cores (ESP32, S3; twin with a 25 ms load). Run: `bash scripts/scenarios.sh two-cores`
- The private firmware with its simulated machine: 0 vibration gaps instead of 2515 (session only, nothing kept here).
- Next step will use: `icount: 0` to 2 for sampling firmware; `models/` SPI model base, inputs of a model.
- Open: the unpatched QEMU does not start this spike, so its numbers are missing; the faulty lines are Espressif's.

### phase-25/01 — done (dd7d30e)
- `flash_size` (simora/engines/qemu.py): the flash is as large as the image header asks for, up to 16 MB, on QEMU and esp-emulator.
- Step `send: {serial: "text\n"}`: `type(bytes)` of every engine, to the console UART.
- spikes/console on ESP32-S3, C6 (partition above 8 MB) and STM32G0. Run: `bash scripts/scenarios.sh console`
- Next step will use: a spike of our own with a sampling and a computing task; `board: {icount: n}`.
