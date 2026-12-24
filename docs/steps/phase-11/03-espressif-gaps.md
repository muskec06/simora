# Phase 11 / 03 — Sleep on the ESP32-S3, AnalogStream on the ESP32

**Goal:** the two features that Simora refuses on QEMU boards.

**Seen:** on the S3 `esp_light_sleep_start` never returns; on the first ESP32 the ADC's DMA goes through I2S0 and gives no samples.

**To do**
- QEMU patches as for the ESP32 and C3 (docs/lessons.md, "Sleep is not in Espressif's QEMU"): RTC_CNTL sleep and wake of the S3 (timer, EXT0/1, GPIO).
- I2S0 in ADC mode with its DMA descriptors, clocked by the I2S divider.
- Remove the refusals in `check_engine`; docs/limits.md.

**Done when:** the feature matrix shows "yes" for both; the ESP32's and C3's sleep scenarios are unchanged.

**Out of scope:** the ULP, touch wake-up.
