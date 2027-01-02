#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds one firmware for the i.MX RT1064 EVK with NXP's drivers alone: bash build.sh <name>  ->  out/<name>/firmware.elf
# <name>: sdk, sdk-no-sda (the I2C data pad is not routed): main.c here.
# The drivers (MCUXpresso SDK, BSD-3-Clause) are the ones PlatformIO fetches for Zephyr on this board; nothing of them is in this repository. The compiler and
# the CMSIS core headers are PlatformIO's too (toolchain-gccarmnoneeabi, framework-cmsis).
set -e
cd "$(dirname "$0")"
packages=$HOME/.platformio/packages
sdk=$packages/framework-zephyr/_pio/modules/hal/nxp/mcux/mcux-sdk-ng
[ -d "$sdk/drivers/lpuart" ] || (cd ../own-zephyr && pio run -s -e mimxrt1064_evk)
find_gcc() { for d in "$packages"/toolchain-gccarmnoneeabi*/bin; do case "$("$d/arm-none-eabi-gcc" -dumpversion 2>/dev/null)" in 12.*) echo "$d/arm-none-eabi-gcc"; return;; esac; done; }
gcc=$(find_gcc)
[ -n "$gcc" ] || { pio pkg install -g -s -t "platformio/toolchain-gccarmnoneeabi@~1.120301.0"; gcc=$(find_gcc); }
[ -f "$packages/framework-cmsis/CMSIS/Core/Include/core_cm7.h" ] || pio pkg install -g -s -t platformio/framework-cmsis
case "$1" in
  sdk) flags=() ;;
  sdk-no-sda) flags=(-DNO_SDA) ;;
  *) echo "unknown name: $1" >&2; exit 2 ;;
esac
device=$sdk/devices/RT/RT1064
mkdir -p "out/$1"
"$gcc" -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard -O2 -g -std=gnu11 -ffunction-sections -fdata-sections -fno-builtin \
  -DCPU_MIMXRT1064DVL6A "${flags[@]}" \
  -I"$device/MIMXRT1064" -I"$device/MIMXRT1064/drivers" -I"$device/periph" -I"$sdk/drivers/common" -I"$sdk/drivers/igpio" -I"$sdk/drivers/lpuart" \
  -I"$sdk/drivers/lpi2c" -I"$sdk/drivers/pit" -I"$packages/framework-cmsis/CMSIS/Core/Include" \
  main.c startup.c "$device/MIMXRT1064/system_MIMXRT1064.c" "$device/MIMXRT1064/drivers/fsl_clock.c" "$sdk/drivers/common/fsl_common.c" \
  "$sdk/drivers/common/fsl_common_arm.c" "$sdk/drivers/igpio/fsl_gpio.c" "$sdk/drivers/lpuart/fsl_lpuart.c" "$sdk/drivers/lpi2c/fsl_lpi2c.c" "$sdk/drivers/pit/fsl_pit.c" \
  -nostartfiles --specs=nano.specs --specs=nosys.specs -Wl,--gc-sections -Wl,--no-warn-rwx-segments -T link.ld -o "out/$1/firmware.elf"
