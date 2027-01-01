# Phase 44 / 01 — A byte takes its time on the STM32's UARTs

**Why:** Renode's two STM32 UARTs send a byte when it is written and keep what comes in a queue without an end. A log costs nothing, nothing is overrun, TXE and TC are the same.

**To do** (simora)
- `SimoraStm32Uart` (simora/engines/Stm32Uart.cs) for every STM32: both register layouts, LPUART, FIFO; the clocks from ClockTree.cs; DMA both ways at any rate.
- spikes/uart-time with ST's HAL on F411, F103, G071, L476; the twin is overrun.
- Every STM32 scenario with it.

**Out of scope:** break, mute mode, auto-baud, half duplex, CTS and RTS, waking from STOP by a byte.

**Done when:** 96 bytes at 9600 baud are on the line for 100 ms, and the register is free 1 ms earlier; all STM32 scenarios as intended on Actions.
