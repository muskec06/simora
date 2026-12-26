# Phase 29 / 04 — A sleeping ESP32 costs no time

**Goal:** an ESP32 app that sleeps runs at least as fast as one that waits.

Found by the gate of phase 28: 20 s of examples/battery_logger on the ESP32-C3 take 58 s of computer time, 98 % of them light sleep. The RTC models let the CPU
spin until the wake-up, one register read after the other. On the STM32s sleep costs nothing.

**To do**
- Measure the pace of a sleeping app on the ESP32, S3 and C3 first (light and deep sleep).
- QEMU: the CPU halts while the RTC model sleeps and goes on at its wake-up; `power_time`, the timer groups and the pin wake-up keep their results.
- A check that watches the pace, as checks/net_pace.py does for the network.

**Done when:** battery_logger keeps real time on the three chips; the scenarios sleep, battery, power-time and flash-wear pass with their twins, unchanged.

**Out of scope:** esp-emulator (C5, C6).
