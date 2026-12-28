# Phase 33 — Nuvoton NuMicro (the owner's wish, 2026-12-28)

First chip: M031/M032 (Cortex-M0, 48 MHz). Then the M480 (Cortex-M4F, 192 MHz), if its units turn out to be the same ones.

**Tried before writing this:** Nuvoton's `SampleCode/Template` (M031BSP, Apache-2.0) as it comes, built with the Arm GCC that PlatformIO brings, on Renode with flash, RAM, NVIC, SysTick and three
register scripts of a few lines (SYS, CLK, UART0): it prints `Hello World`. Renode 1.17 has no NuMicro model (its `nuvoton_npcx9` is another family), so every unit below is written here,
from the package's register headers and Nuvoton's reference manual. PlatformIO has no Arm chip of Nuvoton: firmware comes as an ELF file (Keil, NuEclipse, GCC, Zephyr).

| Step | What | Done when |
| --- | --- | --- |
| 01 | The chip: clock tree (HIRC, HXT, PLL), SYS and its write lock, pin functions, UART0 to 7, GPIO with interrupts, TIMER0 to 3, WDT; `simora init app.elf --board M032...` | the package's UART, GPIO and TIMER samples as they come, each with a twin that fails |
| 02 | Buses: I2C0/1 and SPI0, QSPI0 as SPI, with parts, stuck bus, clock mode and rate; what a part gets without its pins or clock | I2C and SPI samples and three parts, with twins |
| 03 | ADC, PWM and BPWM, PDMA for UART, SPI and ADC, flash (FMC) writes, reset reasons, power-down | the same, and `drive`, `analog`, `pwm`, `flash_years` in scenarios |
| 04 | M480: what is shared, what differs (EMAC, CAN, FPU); a Zephyr build for the NuMaker-PFM-M487 beside the package's samples | its samples of 01 to 03 with twins, or a list of what is missing |
| 05 | The page (a board, pins, own project) and the gate | full run green, report |

**Not in it:** a Verino backend for the NuMicro (a phase of its own in Verino; the page's assistant and examples need it), USB, the 8051 chips (N76E003 and its like: another core that no engine here runs).
Nuvoton's code is not copied into this repository; checks fetch it by commit. Each step gets its own file when the phase begins.
