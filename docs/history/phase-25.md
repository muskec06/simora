# Phase 25 — older handoff notes

### phase-25/04 — done (5a61864)
- `analog: {GPIO1: {offset: 1.5, sine: {amp: 1, hz: 50}}}` in volts, or a file: `engine.follow(pin, signal, since)` on QEMU (patch 0023) and Renode (AnalogSignal.cs).
- spikes/analog-signal on ESP32-S3, ESP32, C3, F411, F103, L476, RT1064, nRF52840: 51.2 kHz, 1000 mV at 50 Hz and 300 mV at 150 Hz as set. esp-emulator: refused by the check.
- Run: `bash scripts/scenarios.sh analog-signal`. Verino's stream lost samples after 256 on the ESP32 family: fixed there.
- Next step will use: `analog` for the current channel, models/iis3dwb for the vibration.
- Open: the S3 and C3 give 52083 Hz for 51200 asked (docs/lessons.md); the firmware of 25/05 asks for that rate.

### phase-25/03 — done (ce84156)
- simora/signals.py (`Signal(spec, base).at(seconds)`), `RegisterDevice.input_at(name, t)` and `follow()`; schema `$defs/signal` in scenario and board; refused by the check when it cannot work.
- models/iis3dwb: 26.667 kHz, FIFO, INT1/INT2 as planned lines. spikes/vibration on ESP32-S3 (tone, recording) and STM32F411. Run: `bash scripts/scenarios.sh vibration`
- 10 s on the S3: 266670 samples, none lost, the tone 1000 mg as set. Trace: 1.1 MB per virtual second.
- Next step will use: `Signal` for the board's analog pins (`analog: {GPIO1: {sine: ...}}`).
- Open: INT1 and INT2 are tested in the model only, no firmware waits for them; Renode needs 11 s of wall time per second at this rate.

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
