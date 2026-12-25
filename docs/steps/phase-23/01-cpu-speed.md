# Phase 23 / 01 — No board computes faster than its chip

**Goal:** a loop that is too slow on the bench is not fast enough here.

**To do**
- Measure instructions per virtual second on every engine.
- Renode gives each CPU 100 MIPS: set the chip's own speed (Arm's DMIPS/MHz x clock), at most 100; `board: {mips: n}` to change it.
- docs/limits.md says what each board runs at.

**Done when:** the measured speed is the computed one on the G0, C0, F1 and nRF52840; their spikes still pass and their twins still fail.

**Out of scope:** cycle accuracy, flash wait states, caches; a faster ESP32 on QEMU (host time).
