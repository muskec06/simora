# Renode: SCR.SLEEPDEEP survives a machine reset, so WFI stops SysTick after a wake from STANDBY

To file at https://github.com/renode/renode/issues/new (the maintainer files it; status: drafted 2026-12-24).

**Where:** Renode 1.17.0, `IRQControllers.NVIC`.

`NVIC.Reset()` does not clear `DeepSleepEnabled`. On the chip SCB->SCR is 0 after every reset (ARMv7-M reference manual, System Control
Register), which includes the reset that ends STANDBY.

**Effect:** firmware sets SLEEPDEEP, enters STANDBY and is woken by a reset. From then on every plain `WFI` is taken as deep sleep: SysTick stops,
and an idle loop that waits for the next tick never ends. HAL's `HAL_PWR_EnterSTANDBYMode` sets the bit and never clears it.

**Reproduce:** STM32F411, a program that prints a counter kept in a backup register, waits 100 ms with `WFI` on SysTick and enters STANDBY with the
RTC wake-up timer. The first wake prints; the wait after it does not return.

**Fix used in Simora:** the power controller model sets `nvic.DeepSleepEnabled = false` in its own `Reset()`.
