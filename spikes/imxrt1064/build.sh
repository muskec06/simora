#!/bin/sh
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds spikes/imxrt1064 into .pio-less ./out/firmware.elf. Needs MCUX_SDK_DIR (a checkout of
# nxp-mcuxpresso/mcux-sdk with devices/MIMXRT1064), CMSIS_DIR (CMSIS/Core/Include) and arm-none-eabi-gcc.
set -e
here=$(cd "$(dirname "$0")" && pwd)
D=${MCUX_SDK_DIR:?set MCUX_SDK_DIR}/devices/MIMXRT1064
C=${CMSIS_DIR:-$HOME/.platformio/packages/framework-cmsis/CMSIS/Core/Include}
GCC=${ARM_GCC:-$(ls $HOME/.platformio/packages/toolchain-gccarmnoneeabi/bin/arm-none-eabi-gcc)}
mkdir -p "$here/out"
"$GCC" -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard -Os -g -ffreestanding \
  -DCPU_MIMXRT1064DVL6A -D__NO_SYSTEM_INIT -D__START=main -DSTARTUP_FROM_RESET \
  -I"$D" -I"$C" -nostartfiles -Wl,--gc-sections -T"$D/gcc/MIMXRT1064xxxxx_ram.ld" \
  "$D/gcc/startup_MIMXRT1064.S" "$here/main.c" -o "$here/out/firmware.elf" -Wl,-Map="$here/out/firmware.map"
"$(dirname "$GCC")/arm-none-eabi-size" "$here/out/firmware.elf"
