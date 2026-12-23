#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds spikes/nrf52840 into out/firmware.elf with Nordic's MDK (start-up code, linker script and register headers,
# BSD-3-Clause; its system file does not compile there, a header is missing) as PlatformIO's nRF5 Arduino core carries it: pio pkg install -g -p nordicnrf52 \
#   -t framework-arduinonordicnrf5 -t toolchain-gccarmnoneeabi. Nothing of the Arduino core itself is used.
set -e
here=$(cd "$(dirname "$0")" && pwd)
SDK=${NRF_MDK_DIR:-$HOME/.platformio/packages/framework-arduinonordicnrf5/cores/nRF5/SDK/components}
GCC=${ARM_GCC:-$HOME/.platformio/packages/toolchain-gccarmnoneeabi/bin/arm-none-eabi-gcc}
mkdir -p "$here/out"
"$GCC" -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard -Os -g -Wall -DNRF52840_XXAA -DARDUINO=1 -DCONFIG_GPIO_AS_PINRESET \
  -D__STACK_SIZE=4096 -D__HEAP_SIZE=0 -I"$SDK/device" -I"$SDK/toolchain" -I"$SDK/toolchain/CMSIS/Include" \
  -ffunction-sections -Wl,--gc-sections -Wl,--no-warnings --specs=nano.specs --specs=nosys.specs -L"$SDK/toolchain/gcc" -Tnrf52840_xxaa.ld \
  "$SDK/toolchain/gcc/gcc_startup_nrf52840.S" "$here/main.c" -o "$here/out/firmware.elf"
"$(dirname "$GCC")/arm-none-eabi-size" "$here/out/firmware.elf"
