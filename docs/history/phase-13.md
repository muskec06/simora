# Phase 13 — STM32H743 (history)

### phase-13/01-h743-core and 02-h743-buses — done (c45757a)
- What exists: stm32h743.repl with `platform_copy()`, Stm32H7Rcc.cs, Stm32H7Spi.cs, the H7 in Stm32Iwdg.cs and Stm32F4Dma.cs, 29 spikes with twins (the F767 has 28).
- Found: Verino wrote SYSCFG before its clock was on (fixed there); Renode's H7 RCC loses the enable bits of units it does not model.
- Decision: 400 MHz (voltage scale 1), as any revision of the chip allows it.
