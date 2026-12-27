# Phase 31 / 01b — An STM32 runs at the clock its firmware set

**Goal:** an STM32 app without Verino keeps the right time with no hint in the scenario.

**Known:** Renode's SysTick, timers and UARTs count at a frequency written in the platform; the scenario's `systick_hz` sets it, else 72 MHz (generated platforms). Verino's
apps match. An STM32Cube app at the reset clock (HSI, 16 MHz on the F4) ran 4.5 times too fast on 2026-12-27: `HAL_Delay(500)` took 0.11 s, and nothing said so.
Arduino's BlackPill core (96 MHz) was wrong the other way: 0.7 s.

**To do**
- The clock comes from the RCC registers as the firmware wrote them (clock source, PLL, AHB and APB prescalers, the timers' factor 2; reference manuals), at each change,
  for SysTick, the timers, UARTs, I2C and SPI rates of every family in the workbench. The crystal: `hse_hz` of the board, with the boards' real values.
- `systick_hz` in a scenario stays valid and wins; where it differs from what the firmware set, the report says so.
- spikes/own: STM32Cube with CubeMX's usual clock set-up and with none, and Arduino, on every family; time and baud rate held, with twins.

**Done when:** spikes/own passes on every STM32 family without `systick_hz`, and the full set of STM32 scenarios passes unchanged.

**Out of scope:** low-power clocks, MCO, clock security.
