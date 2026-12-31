# Phase 39: handoff notes

### phase-39/01 — done (f51009e)
- What exists: `Follow` and `Clock` in simora/engines/PowerTime.cs, `Speed()` in ClockTree.cs and Numicro.cs, `DMIPS_PER_MHZ` in simora/stm32gen.py and numicro.py, spikes/cpu-clock (five boards).
- Measured: 200 ms of work at the full clock and 200 ms at half of it, to the millisecond. `board.mips` had no effect on STM32 and nRF52840 since phase 33, it has now.
- Checked: full Actions run 52939711806: 1148 of 1155 pairs ok, 30 of 32 jobs. The 7 were too tight: timer wanted the first second to the millisecond, vibration a mean without its noise. Mended (verino e4b7797), 19 pairs ok here.
- Open: Verino's STM32 scenarios still fix `systick_hz`, so SysTick is too fast until the PLL runs; without the key the units follow the firmware.
