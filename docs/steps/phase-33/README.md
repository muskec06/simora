# Phase 33 — Nuvoton NuMicro, and Simora inside PlatformIO (the owner's wish, 2026-12-28; it goes before phase 32)

First chip: M031/M032 (Cortex-M0, 48 MHz). Then the M480 (Cortex-M4F, 192 MHz), if its units turn out to be the same ones.

**Tried before writing this:** Nuvoton's `SampleCode/Template` (M031BSP, Apache-2.0) as it comes, built with the Arm GCC that PlatformIO brings, on Renode with flash, RAM, NVIC, SysTick and three
register scripts of a few lines (SYS, CLK, UART0): it prints `Hello World`. Renode 1.17 has no NuMicro model (its `nuvoton_npcx9` is another family), so every unit below is written here,
from the package's register headers and Nuvoton's reference manual. PlatformIO has no Arm chip of Nuvoton.

**Also tried, PlatformIO:** a platform of four small files (platform.json, platform.py, one board, two build scripts) builds the same sample with `pio run`, and a custom target runs it on Renode.
The same kind of target in an ordinary ESP32-S3 project ran both scenario files of `sim/` with `pio run -t simulate`: green, and the twin red. It shows in the IDE's project tasks.
Learned: StdDriver is built as sources, not as a library (retarget.c overrides a weak `_write`); the target hangs on `buildprog`, since an ESP32 needs its .bin files; an exit code 2 is not a
twin that failed; `pio pkg uninstall` of a platform takes the shared compiler with it.

Revised 2026-12-28 at the owner's request, smaller: four steps bring a useful M031, then the owner looks and decides. A step whose unit turns out harder than expected is cut, not stretched.

| Step | What | Done when |
| --- | --- | --- |
| 01 | The chip: clock tree, SYS and its write lock, pin functions, UART, GPIO with interrupts, TIMER, WDT; `simora init app.elf --board M032SE` | the package's UART, GPIO and TIMER samples as they come, each with a twin that fails |
| 02 | PlatformIO: `pio run -t simulate` for every project and board (`simora init` offers the line); a NuMicro platform used from a folder, so that `pio run` builds M031 firmware | one own project per chip family runs from PlatformIO with its twin; a wrong build says so |
| 03 | I2C and SPI with the parts that Simora has: stuck bus, clock mode and rate, a bus without its pins or clock | the package's I2C and SPI samples and three parts, with twins |
| 04 | ADC and PWM; the page (a board, its pins, own project); the gate | `analog` and `pwm` in scenarios, with twins; full run green, report |

**After 04, only what the owner picks:** M480 (Cortex-M4F) with a Zephyr build; PDMA, flash writes, power-down and reset reasons; upload to a board and publishing the platform; CMSIS `.csolution.yml`,
Keil and NuEclipse projects in `simora init`; a Verino backend. USCI, USB, I2S, EBI and ACMP wait for somebody who needs them.

**Not in it:** a Verino backend for the NuMicro (a phase of its own in Verino; the page's assistant and examples need it), USB, the 8051 chips (N76E003 and its like: another core that no engine here runs).
Nuvoton's code is not copied into this repository; checks fetch it by commit. Step 01 is split: 01a the chip, 01b `simora init` and the report.

**The owner decides:** where the platform of 02 is published. A platform needs its own repository to be installed by name or address, and people expect an open licence (T-015 forbids one in this repository).
Until then it is used from a folder.

## CubeMX: what is worth doing (assessment, not in this phase)

| Way | Worth it? |
| --- | --- |
| The .ioc as a source of facts: pins, buses, clock, crystal, for the scenario's board and as a check against what the firmware really sets up (pinscan.py) | yes, small: `simora init` reads the chip, the crystal and the UARTs already |
| A CubeMX project built by PlatformIO: Simora writes a `platformio.ini` beside it (`src_dir`, include folders, framework stm32cube), the code stays | yes, middling: middleware (FreeRTOS, USB) is the hard part. stm32pio (MIT) does this but calls CubeMX itself |
| .ioc to a Verino app: pins.h, buses and clock are written, the user's own code is not | yes, after the two above, in Verino; an assistant can move the rest and Simora shows whether it still behaves |
| Translating HAL code by a program, or a CubeMX project for a Nuvoton chip | no: the registers and drivers have nothing in common, and ST's licence terms for generated code must be read first. The scenario moves instead: the same `sim/` checks the old and the new firmware |
