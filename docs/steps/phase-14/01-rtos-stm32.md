# Phase 14 / 01 — FreeRTOS on stand-alone STM32 (Verino)

**Goal:** the same app with `verino_rtos.h` builds and runs on the STM32 boards without a CubeMX project.

**To do**
- Verino's pre-script builds the kernel that ST's Cube package brings (MIT; the C0 package has none: find a source with the same licence)
  when a file of the project includes verino_rtos.h; a generated FreeRTOSConfig.h (static memory only, 1000 Hz, priority 5 masks).
- stm32cube.cpp: HAL's tick and the kernel's from one SysTick, `delay_ms` gives the CPU away, bus locks, app in a task of its own.
- Simora: examples/rtos on four families with failing twins.

**Done when:** the pairs pass and the twins fail; an app without verino_rtos.h has the same size as before.

**Out of scope:** nRF52840 and i.MX RT1064 (02), tickless idle.
