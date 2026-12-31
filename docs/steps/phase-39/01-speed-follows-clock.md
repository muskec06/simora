# Phase 39 / 01 — CPU speed follows the clock

On Renode a board runs its family's instructions per second whatever clock the firmware set: an STM32 left on its 16 MHz oscillator computes as fast here as one at 100 MHz.
A deadline that is missed on the bench passes here.

**To do** (simora)
- Measure first: what the firmware's clock is at the start and in the normal work of the STM32 and M031/M032 scenarios, and how many run below the family's top clock.
- Where the model knows the clock tree (STM32, NuMicro), the instructions per second follow it: the family's DMIPS for each MHz, at most Renode's 100. `mips:` in a scenario still decides alone.
- Scenario with its twin: a computation of a known number of instructions takes a time that belongs to the clock set; the twin leaves the PLL off.

**Done when:** the pair is ok on three STM32 families and the M032, every scenario pair of these boards is ok, docs/limits.md says what still does not follow.
**Out of scope:** flash wait states and caches, the ESP32 family, i.MX RT and nRF52840 (their clock is fixed in Verino's use).
