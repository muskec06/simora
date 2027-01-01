# Phase 44 / 02 — The same on the ESP32, S3 and C3

**To do** (simora)
- Measure what QEMU's esp32_uart does: the time of a byte, the 128-byte FIFO, TX_DONE, overflow, RX time-out. Mend what has no time (QEMU patch).
- spikes/uart-time on the ESP32 and C3 with ESP-IDF's driver, twins.

**Done when:** pairs on the ESP32 and C3; the console of a run is not slower to follow than before.
