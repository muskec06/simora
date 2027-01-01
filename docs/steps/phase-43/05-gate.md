# Phase 43 / 05 — Phase gate

Full Actions run, phase report, history, version and CHANGELOG, the next phase's step files.

For the CHANGELOG (0.11.0):

- Nuvoton M031/M032: the two analog comparators, with hysteresis, window, latch, filter, the timers' capture and waking the chip. Nuvoton's samples for them run unchanged.
- `fault: {rh: {mode: stretching, after_bytes: 2, for: 3ms}}`: a part holds SCL inside each transfer, on the chip's own I2C unit, on all boards but the C5 and C6.
- `fault: stuck` (SDA low) on the ESP32's, S3's and C3's own I2C units too; `simora stress` and the page have it there.
- Workbench: the example "Keeps its count" with the supply slider; the assistant can set the supply (`supply`). One evaluation task more (pulse-meter).
- QEMU has a new archive (`simora setup`).
