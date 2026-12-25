# Phase 20 / 02 — The clock after 49 days on the ESP32 family

**Goal:** `clock: {millis_turns_in: 3s}` works on QEMU, and on esp-emulator if it lets memory be written.

**To do**
- Find how Verino's millis() and micros() come from esp_timer on ESP-IDF (64 bits, cut to 32) and what has to be moved: the hardware counter in QEMU, or an offset.
- spikes/long-run with twins on the ESP32, S3 and C3; then `SIMORA_CLOCK=2s` over the network and timer examples.
- An engine without it says so with a message, never silently (SIMORA_CLOCK included: today it skips the ESP32 family without a word).

**Done when:** the pairs behave on three chips, or docs/limits.md says why not.

**Out of scope:** FreeRTOS's tick count.
