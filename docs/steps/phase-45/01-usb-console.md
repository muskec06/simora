# Phase 45 / 01 — The console of an Arduino board is on USB

**Why:** `Serial` of most ESP32-C3 and S3 boards is the chip's USB serial unit. Espressif's QEMU reads 0 there: `simora init` says that the firmware prints nothing, and a program that waits for a
terminal never starts.

**To do** (simora)
- QEMU: the unit's two endpoints, interrupts, start-of-frame packets and IN tokens; `board.uart: usb`; the step `usb: plugged | closed | unplugged`.
- `simora init` and the workbench's own projects listen there when UART0 has no line of the app.
- spikes/usb-console (Arduino) and usb-console-idf (ESP-IDF) with twins: a terminal, a charger, a program that waits for a terminal.

**Out of scope:** C5 and C6, TinyUSB on the S3's OTG unit, JTAG, the reset by DTR and RTS.

**Done when:** pairs on the C3 and S3, and `simora init` on an Arduino project writes `uart: usb`.
