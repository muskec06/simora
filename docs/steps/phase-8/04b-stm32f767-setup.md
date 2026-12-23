# Phase 8 / 04b — STM32F767: chip setup

**Goal:** the F767 fails the same set-up mistakes as the generated STM32 platforms.

**To do**
- Import the F767ZI from stm32-data (chip and rcc_f7 registers) for its signals and enable bits; the hand-written platform stays
  unless generating it is simpler.
- `bus_needs`, `clock_gates` and `analog_pins` for it in renode.py (`_strict_stm32` runs on generated platforms only).
- A chip-setup env nucleo_f767zi with its twin.

**Done when:** chip-setup and every F767 pair are green.

**Out of scope:** Ethernet pins (RMII), caches, low-power clock gating.
