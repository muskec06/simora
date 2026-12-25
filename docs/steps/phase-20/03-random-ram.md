# Phase 20 / 03 — RAM that is not zero on the ESP32 family

**Goal:** the default of the Renode boards also on QEMU, and on esp-emulator if it offers a way.

**To do**
- Fill DRAM and RTC memory before the ROM starts, with a fixed seed; `board: {ram: zero}` turns it off.
- spikes/cold-start with twins (`__NOINIT_ATTR`); what the ROM and the bootloader clear is noted in docs/lessons.md.

**Done when:** the pair behaves on the ESP32, S3 and C3; esp-emulator works or is in docs/limits.md.

**Out of scope:** RAM that keeps part of its content over a short power cut.
