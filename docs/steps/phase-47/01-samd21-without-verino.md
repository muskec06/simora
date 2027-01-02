# Phase 47 / 01 — The SAMD21 runs firmware as it is

**Goal:** an unchanged Arduino sketch for an Arduino Zero blinks, reads a button and talks on its serial line in Simora.

**To do**
- First the licences: the device files (PlatformIO's framework-cmsis-atmel; the repository says BSD-2-Clause, the files themselves were not read), the Arduino core (LGPL: built by the user's PlatformIO, nothing copied). If the device files may not be used: stop and ask.
- Read what Renode 1.17 has: platforms/cpus/atsamd21j17d-aft.repl (SAMD5_UART, SAMD21_Timer, SAMD21_GPIO, SAMD21_RTC). Write down what is wrong or missing for the SAMD21G18A (256 KB flash, 32 KB RAM).
- Platform `samd21:ATSAMD21G18A` with Simora's console, pins, edges and line times; SYSCTRL and GCLK as far as start-up waits for them; PORT with multiplexer and pulls; EIC; SERCOM as a UART; TC; NVMCTRL reads.
- The console is the programming port's serial line (SERCOM5, `Serial`); the chip's own USB is out of scope.
- `simora init` and `pio run -t simulate` know the board `zero` (debug port and USB bootloader offsets: 0x0 and 0x2000).

**Done when:** blink, button and serial sketches pass with twins that fail; the same source of facts (data sheet table) is named for each register model.

**Out of scope:** the chip's USB, I2S, touch (PTC), other SAMD21 packages, SAMD51; any comparison with a board.
