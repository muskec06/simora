# Phase 31 / 05b — Buses that the firmware drives by hand

**Goal:** a part on software SPI answers as it does on the chip's SPI unit. The fourth trial of 31/05 (Adafruit's MAX31855 example as it comes) could not be simulated.

**To do**
- A part with `pins: {sck, mosi, miso}` beside `cs`: its model hears every clock edge of those pins, on QEMU, Renode and esp-emulator. The HX711 and 74HC165 paths (QEMU patches
  0003 and 0005, PinParts.cs, engines/esp-part/pins.c) are the pattern: the engine shifts the bits, the model gets whole bytes. Measure the clock that each engine keeps up with.
- The same for software I2C, if it is small; else named in docs/limits.md with the reason.
- `simora init` says it when a firmware moves the pins of no unit; the page offers the four pins (`appparts.connections`).
- A scenario and its twin on each engine; the trial's project as the first of them.

**Done when:** the unchanged MAX31855 example reads the set temperature on an ESP32-S3, a C6 and an STM32, each with a twin that fails.

**Out of scope:** parts with several data lines (QSPI, SDIO).

**Changed while doing it:** not on a C6: esp-emulator hands a pin change to a part 2 to 7 us late, so `check` refuses it by name. Software I2C stays in docs/limits.md: a protocol of
its own on both engines, and no trial has needed it.
