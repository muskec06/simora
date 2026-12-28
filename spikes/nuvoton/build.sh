#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds one firmware for the M031/M032: bash build.sh <name>  ->  out/<name>/firmware.elf
# <name> is a sample of Nuvoton's M031BSP as it comes (SampleCode/StdDriver/<name>/main.c), or setup, setup-locked, setup-clock, setup-pin: setup.c here,
# or bus, bus-qspi, bus-pin, bus-clock, bus-mode, bus-mode1, bus-fast, bus-2mhz, bus-stuck: bus.c here, or analog, analog-pin,
# analog-clock, analog-dead: analog.c here. wave: the sample PWM_OutputWaveform with the level that the package forgets.
# The package (Apache-2.0) is fetched by commit into ~/.cache/simora/m031bsp, nothing of it is in this repository. The compiler and the CMSIS core
# headers are PlatformIO's (toolchain-gccarmnoneeabi, framework-cmsis).
set -e
cd "$(dirname "$0")"
commit=ccc1db4451934a53a210043de1461e5fdaae91af
bsp=${M031BSP:-$HOME/.cache/simora/m031bsp}
if [ ! -f "$bsp/Library/StdDriver/src/retarget.c" ]; then
  rm -rf "$bsp.part"
  git clone -q --filter=blob:none --no-checkout https://github.com/OpenNuvoton/m031bsp "$bsp.part"
  git -C "$bsp.part" sparse-checkout set Library/Device Library/StdDriver SampleCode/StdDriver SampleCode/Template
  git -C "$bsp.part" checkout -q "$commit"
  mv "$bsp.part" "$bsp"
fi
packages=$HOME/.platformio/packages
find_gcc() { for d in "$packages"/toolchain-gccarmnoneeabi*/bin; do case "$("$d/arm-none-eabi-gcc" -dumpversion 2>/dev/null)" in 12.*) echo "$d/arm-none-eabi-gcc"; return;; esac; done; }
gcc=$(find_gcc)
[ -n "$gcc" ] || { pio pkg install -g -s -t "platformio/toolchain-gccarmnoneeabi@~1.120301.0"; gcc=$(find_gcc); }
[ -f "$packages/framework-cmsis/CMSIS/Core/Include/core_cm0.h" ] || pio pkg install -g -s -t platformio/framework-cmsis
device=$bsp/Library/Device/Nuvoton/M031
case "$1" in
  setup) main=(setup.c) ;;
  setup-locked) main=(-DLOCKED setup.c) ;;
  setup-clock) main=(-DNO_CLOCK setup.c) ;;
  setup-pin) main=(-DNO_PIN setup.c) ;;
  bus) main=(bus.c) ;;
  bus-qspi) main=(-DQUAD -DGPIO_SS bus.c) ;;
  bus-pin) main=(-DNO_SDA bus.c) ;;
  bus-clock) main=(-DQUAD -DGPIO_SS -DNO_CLOCK bus.c) ;;
  bus-mode) main=(-DFLASH_MODE=SPI_MODE_3 bus.c) ;;
  bus-mode1) main=(-DFLASH_MODE=SPI_MODE_1 bus.c) ;;
  bus-fast) main=(-DI2C_HZ=1000000 bus.c) ;;
  bus-2mhz) main=(-DI2C_HZ=2000000 bus.c) ;;
  bus-stuck) main=(-DNO_RECOVERY bus.c) ;;
  analog) main=(analog.c) ;;
  analog-pin) main=(-DNO_PIN analog.c) ;;
  analog-dead) main=(-DNO_DEAD analog.c) ;;
  wave) mkdir -p out/wave; sed 's/^    PWM_Start(PWM0, 0x3F);/    PWM_SET_OUTPUT_LEVEL(PWM0, 0x3F, PWM_OUTPUT_NOTHING, PWM_OUTPUT_NOTHING, PWM_OUTPUT_LOW, PWM_OUTPUT_HIGH);\n&/' \
          "$bsp/SampleCode/StdDriver/PWM_OutputWaveform/main.c" > out/wave/main.c; main=(out/wave/main.c) ;;
  analog-clock) main=(-DNO_CLOCK analog.c) ;;
  *) main=("$bsp/SampleCode/StdDriver/$1/main.c") ;;
esac
mkdir -p "out/$1"
"$gcc" -mcpu=cortex-m0 -mthumb -Os -g -ffunction-sections -fdata-sections -I"$device/Include" -I"$bsp/Library/StdDriver/inc" -I"$packages/framework-cmsis/CMSIS/Core/Include" \
  -Wl,--gc-sections -Wl,--no-warnings --specs=nano.specs --specs=nosys.specs -T"$device/Source/GCC/gcc_arm_128k.ld" "$device/Source/system_M031Series.c" \
  "$device/Source/GCC/startup_M031Series.S" "$device/Source/GCC/_syscalls.c" "$bsp"/Library/StdDriver/src/*.c "${main[@]}" -o "out/$1/firmware.elf"
