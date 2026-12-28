# Phase 33 — Nuvoton NuMicro, and Simora inside PlatformIO (the owner's wish, 2026-12-28; it goes before phase 32)

First chip: M031/M032 (Cortex-M0, 48 MHz). Then the M480 (Cortex-M4F, 192 MHz), if its units turn out to be the same ones.

**Tried before writing this:** Nuvoton's `SampleCode/Template` (M031BSP, Apache-2.0) as it comes, built with the Arm GCC that PlatformIO brings, on Renode with flash, RAM, NVIC, SysTick and three
register scripts of a few lines (SYS, CLK, UART0): it prints `Hello World`. Renode 1.17 has no NuMicro model (its `nuvoton_npcx9` is another family), so every unit below is written here,
from the package's register headers and Nuvoton's reference manual. PlatformIO has no Arm chip of Nuvoton.

**Also tried, PlatformIO:** a platform of four small files (platform.json, platform.py, one board, two build scripts) builds the same sample with `pio run`, and a custom target runs it on Renode.
The same kind of target in an ordinary ESP32-S3 project ran both scenario files of `sim/` with `pio run -t simulate`: green, and the twin red. It shows in the IDE's project tasks.
Learned: StdDriver is built as sources, not as a library (retarget.c overrides a weak `_write`); the target hangs on `buildprog`, since an ESP32 needs its .bin files; an exit code 2 is not a
twin that failed; `pio pkg uninstall` of a platform takes the shared compiler with it.

| Step | What | Done when |
| --- | --- | --- |
| 01 | The chip: clock tree (HIRC, HXT, PLL), SYS and its write lock, pin functions, UART0 to 7, GPIO with interrupts, TIMER0 to 3, WDT; `simora init app.elf --board M032...` | the package's UART, GPIO and TIMER samples as they come, each with a twin that fails |
| 02 | Buses: I2C0/1 and SPI0, QSPI0 as SPI, with parts, stuck bus, clock mode and rate; what a part gets without its pins or clock | I2C and SPI samples and three parts, with twins |
| 03 | ADC, PWM and BPWM, PDMA for UART, SPI and ADC, flash (FMC) writes, reset reasons, power-down | the same, and `drive`, `analog`, `pwm`, `flash_years` in scenarios |
| 04 | M480: what is shared, what differs (EMAC, CAN, FPU); a Zephyr build for the NuMaker-PFM-M487 beside the package's samples | its samples of 01 to 03 with twins, or a list of what is missing |
| 05 | Simora inside PlatformIO: `simora init` offers the target (`extra_scripts`), so `pio run -t simulate` and the IDE's task run every scenario with its twin | an own project of each family, unchanged but for that line; a wrong build says so |
| 06 | A PlatformIO platform for the NuMicro: boards, the vendor's package fetched by commit, `vendor` drivers and FreeRTOS, `debug` build, upload (which programmer is open and may be used is looked up first: Nu-Link) | `pio run` on Linux for M031 and M480 samples, each simulated with its twin |
| 07 | Nuvoton's own project files: `simora init` reads a CMSIS `.csolution.yml` and an ELF file beside a Keil or NuEclipse project; pins and clocks from what the firmware set up, compared with NuTool's saved configuration where a file of it can be had | the package's Template folder as it comes |
| 08 | The page (a board, pins, own project) and the gate | full run green, report |

**Not in it:** a Verino backend for the NuMicro (a phase of its own in Verino; the page's assistant and examples need it), USB, the 8051 chips (N76E003 and its like: another core that no engine here runs).
Nuvoton's code is not copied into this repository; checks fetch it by commit. Each step gets its own file when the phase begins.

**The owner decides:** where 06 is published. A platform needs its own repository to be installed by name or address, and people expect an open licence (T-015 forbids one in this repository).
Until then it is used from a folder.

## CubeMX: what is worth doing (assessment, not in this phase)

| Way | Worth it? |
| --- | --- |
| The .ioc as a source of facts: pins, buses, clock, crystal, for the scenario's board and as a check against what the firmware really sets up (pinscan.py) | yes, small: `simora init` reads the chip, the crystal and the UARTs already |
| A CubeMX project built by PlatformIO: Simora writes a `platformio.ini` beside it (`src_dir`, include folders, framework stm32cube), the code stays | yes, middling: middleware (FreeRTOS, USB) is the hard part. stm32pio (MIT) does this but calls CubeMX itself |
| .ioc to a Verino app: pins.h, buses and clock are written, the user's own code is not | yes, after the two above, in Verino; an assistant can move the rest and Simora shows whether it still behaves |
| Translating HAL code by a program, or a CubeMX project for a Nuvoton chip | no: the registers and drivers have nothing in common, and ST's licence terms for generated code must be read first. The scenario moves instead: the same `sim/` checks the old and the new firmware |
