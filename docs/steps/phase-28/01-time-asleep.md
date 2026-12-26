# Phase 28 / 01 — How long the chip is awake

**Goal:** a run says how much of its time the chip computed, idled, slept lightly and slept deeply, and how long its radio was on.

**To do**
- One interface for the engines, in virtual time: running, idle (WFI, waiti), light sleep or STOP, deep sleep or STANDBY; radio on or off on the ESP32 family.
  Look first at what QEMU's RTC model, the PWR models on Renode and esp-emulator already know; an engine that does not know says so, no guess.
- Report `power_time` (seconds a state). Known distortion: code runs up to 8 times slower than on the ESP32 chips (docs/limits.md, "CPU speed"), so the
  running share is an upper bound; the report says it.
- Twin: the same app without its sleep call.

**Done when:** the shares of an app with a known rhythm match the formula of its periods on one board an engine and chip family; the scenarios for sleep still pass.

**Out of scope:** current (02), the workbench (03).
