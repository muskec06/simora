# Phase 8 / 04 — STM32: UART, ADC, PWM and GPIO port clocks

**Goal:** the rest of the usual set-up mistakes on the STM32 fail too.

**To do**
- UART TX and RX pins and clock; ADC pins in analog mode and clock; GPIO registers written while the port's clock is off do not
  take the value (the classic one). Measure first which of them pass today.
- The F767: its platform generated from stm32-data, or the needs for its hand-written file.

**Done when:** each mistake has a failing stage in chip-setup; the full set is green.

**Out of scope:** DMA requests, low-power clock gating.
