# Phase 25 / 04 — Analog signals from a file

**Goal:** the analog pin follows the same signals as 03, fast enough for a continuous converter at 51.2 kHz.

**To do**
- `analog: {pin: {signal: ...}}` with the formats of 03, handed to the engine ahead of time (a slice of 100 ms is far too coarse), on QEMU for the ESP32-S3 first, then ESP32 and C3.
- Pair: a 50 Hz sine with a harmonic through `adc_continuous`; mean, height and frequency from the formula. Twin: another height.
- Renode boards and esp-emulator: do it if the same way works, else refuse with a sentence.

**Done when:** the pair behaves on the ESP32-S3; every other board passes too or refuses.

**Out of scope:** noise and errors of the real converter, calibration values.
