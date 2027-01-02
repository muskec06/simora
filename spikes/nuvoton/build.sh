#!/usr/bin/env bash
# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# Builds one firmware for the M031/M032: bash build.sh <name>  ->  out/<name>/firmware.elf
# <name> is a sample of Nuvoton's M031BSP as it comes (SampleCode/StdDriver/<name>/main.c), or setup, setup-locked, setup-clock, setup-pin: setup.c here,
# or bus, bus-qspi, bus-pin, bus-clock, bus-mode, bus-mode1, bus-fast, bus-2mhz, bus-stuck, bus-usci, bus-usci-pin, bus-usci-width, bus-usci-fast, bus-usci-stuck: bus.c here, or refused, refused-blind: refused.c, or analog, analog-pin,
# analog-clock, analog-dead: analog.c here, or store, store-one-page, store-no-enable, store-no-erase: store.c here, or sleep, sleep-hirc-timer, sleep-keep-flag, sleep-locked, sleep-no-comp, sleep-lirc-uart, sleep-no-pause: sleep.c, modbus, modbus-soft-de, modbus-early-de: modbus.c, or multidrop, multidrop-no-wake: multidrop.c, or measure, measure-lirc, measure-no-source, measure-no-pin, measure-one-edge, measure-no-input: measure.c, for 16 KB of flash, or dma, dma-no-clock, dma-no-request, dma-burst, dma-crooked, dma-no-pten: dma.c, or usci, usci-no-clock, usci-no-miso, usci-mode1, usci-no-rxpdma, usci-odd, usci-msb, usci-no-flow: usci.c. usci-wake-no-count: USCI_UART_Wakeup with WAKECNT 0. wave: the sample PWM_OutputWaveform with the level that the package forgets; capture, capture-bpwm, capture-pdma: PWM_Capture, BPWM_Capture and PWM_PDMA_Capture with that level; spi-pdma: SPI_PDMA_LoopTest with 100 rounds; crc-pdma: CRC_CRC32_PDMA with a line end; crc-pdma-bytes: the same with bytes in place of words; pdma-small: PDMA_BasicMode for 16 KB of flash. acmp-divider: ACMP_Wakeup with the next step of the reference divider; acmp-hysteresis: ACMP_CompareVBG with the hysteresis on.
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
  bus-usci) main=(-DUSCI bus.c) ;;
  bus-usci-pin) main=(-DUSCI -DNO_SDA bus.c) ;;
  bus-usci-width) main=(-DUSCI -DWIDTH16 bus.c) ;;
  bus-usci-fast) main=(-DUSCI -DI2C_HZ=2000000 bus.c) ;;
  bus-usci-stuck) main=(-DUSCI -DNO_RECOVERY bus.c) ;;
  refused) main=(refused.c) ;;
  refused-blind) main=(-DBLIND refused.c) ;;
  analog) main=(analog.c) ;;
  measure) main=(measure.c); small=1 ;;
  measure-lirc) main=(-DLIRC measure.c); small=1 ;;
  measure-no-source) main=(-DLIRC -DNO_SOURCE measure.c); small=1 ;;
  measure-no-pin) main=(-DNO_TM0 measure.c); small=1 ;;
  measure-one-edge) main=(-DONE_EDGE measure.c); small=1 ;;
  measure-no-input) main=(-DNO_CAPINEN measure.c); small=1 ;;
  capture) mkdir -p out/capture; sed 's/^ *PWM_EnableOutput(PWM0, PWM_CH_0_MASK);/PWM_SET_OUTPUT_LEVEL(PWM0, PWM_CH_0_MASK, PWM_OUTPUT_NOTHING, PWM_OUTPUT_NOTHING, PWM_OUTPUT_LOW, PWM_OUTPUT_HIGH);\n&/' \
          "$bsp/SampleCode/StdDriver/PWM_Capture/main.c" > out/capture/main.c; main=(out/capture/main.c) ;;
  capture-bpwm) mkdir -p out/capture-bpwm; sed 's/^ *BPWM_EnableOutput(BPWM1, BPWM_CH_0_MASK);/BPWM_SET_OUTPUT_LEVEL(BPWM1, BPWM_CH_0_MASK, BPWM_OUTPUT_NOTHING, BPWM_OUTPUT_NOTHING, BPWM_OUTPUT_LOW, BPWM_OUTPUT_HIGH);\n&/' \
          "$bsp/SampleCode/StdDriver/BPWM_Capture/main.c" > out/capture-bpwm/main.c; main=(out/capture-bpwm/main.c) ;;
  multidrop) main=(multidrop.c); small=1 ;;
  multidrop-no-wake) main=(-DNO_WAKE multidrop.c); small=1 ;;
  modbus) main=(modbus.c); small=1 ;;
  modbus-soft-de) main=(-DSOFT_DE modbus.c); small=1 ;;
  modbus-early-de) main=(-DEARLY_DE modbus.c); small=1 ;;
  sleep) main=(sleep.c); small=1 ;;
  sleep-hirc-timer) main=(-DHIRC_TIMER sleep.c); small=1 ;;
  sleep-keep-flag) main=(-DKEEP_FLAG sleep.c); small=1 ;;
  sleep-locked) main=(-DLOCKED sleep.c); small=1 ;;
  sleep-lirc-uart) main=(-DLIRC_UART sleep.c); small=1 ;;
  sleep-no-pause) main=(-DLIRC_UART -DNO_PAUSE sleep.c); small=1 ;;
  sleep-no-comp) main=(-DNO_COMP sleep.c); small=1 ;;
  store) main=(store.c); small=1 ;;
  store-one-page) main=(-DONE_PAGE store.c); small=1 ;;
  store-no-enable) main=(-DNO_ENABLE store.c); small=1 ;;
  store-no-erase) main=(-DNO_ERASE store.c); small=1 ;;
  analog-pin) main=(-DNO_PIN analog.c) ;;
  analog-dead) main=(-DNO_DEAD analog.c) ;;
  wave) mkdir -p out/wave; sed 's/^    PWM_Start(PWM0, 0x3F);/    PWM_SET_OUTPUT_LEVEL(PWM0, 0x3F, PWM_OUTPUT_NOTHING, PWM_OUTPUT_NOTHING, PWM_OUTPUT_LOW, PWM_OUTPUT_HIGH);\n&/' \
          "$bsp/SampleCode/StdDriver/PWM_OutputWaveform/main.c" > out/wave/main.c; main=(out/wave/main.c) ;;
  analog-clock) main=(-DNO_CLOCK analog.c) ;;
  FMC_ReadAllOne) main=(-DPAGE_SIZE_2048 "$bsp/SampleCode/StdDriver/$1/main.c") ;;   # for the parts with 256 KB and more
  FMC_MultiWordProgram) main=(-DPAGE_SIZE_2048 "$bsp/SampleCode/StdDriver/$1/main.c" "$bsp/SampleCode/StdDriver/$1/multi_word_prog.c"); own=$bsp/SampleCode/StdDriver/$1/GCC ;;
  crc-pdma) mkdir -p out/crc-pdma; sed 's/PASS]"/PASS]\\n"/' "$bsp/SampleCode/StdDriver/CRC_CRC32_PDMA/main.c" > out/crc-pdma/main.c; main=(out/crc-pdma/main.c) ;;
  crc-pdma-bytes) mkdir -p out/crc-pdma-bytes; sed 's/PASS]"/PASS]\\n"/; s/PDMA_WIDTH_32, u32Size/PDMA_WIDTH_8, u32Size/' "$bsp/SampleCode/StdDriver/CRC_CRC32_PDMA/main.c" > out/crc-pdma-bytes/main.c; main=(out/crc-pdma-bytes/main.c) ;;
  pdma-small) small=1 main=("$bsp/SampleCode/StdDriver/PDMA_BasicMode/main.c") ;;
  usci) main=(usci.c) ;;
  usci-no-clock) main=(-DNO_CLOCK usci.c) ;;
  usci-no-miso) main=(-DNO_MISO usci.c) ;;
  usci-mode1) main=(-DFLASH_MODE=USPI_MODE_1 usci.c) ;;
  usci-no-rxpdma) main=(-DNO_RXPDMA usci.c) ;;
  usci-odd) main=(-DODD usci.c) ;;
  usci-msb) main=(-DMSB_FIRST usci.c) ;;
  usci-no-flow) main=(-DNO_FLOW usci.c) ;;
  usci-wake-no-count) mkdir -p out/usci-wake-no-count; sed 's/(4 << UUART_PROTCTL_WAKECNT_Pos)/(0 << UUART_PROTCTL_WAKECNT_Pos)/' "$bsp/SampleCode/StdDriver/USCI_UART_Wakeup/main.c" > out/usci-wake-no-count/main.c; main=(out/usci-wake-no-count/main.c) ;;
  dma) main=(dma.c) ;;
  dma-no-clock) main=(-DNO_CLOCK dma.c) ;;
  dma-no-request) main=(-DNO_REQUEST dma.c) ;;
  dma-burst) main=(-DBURST dma.c) ;;
  dma-crooked) main=(-DCROOKED dma.c) ;;
  dma-no-pten) main=(-DNO_PTEN dma.c) ;;
  capture-pdma) mkdir -p out/capture-pdma; sed 's/^ *PWM_EnableOutput(PWM0, PWM_CH_0_MASK);/PWM_SET_OUTPUT_LEVEL(PWM0, PWM_CH_0_MASK, PWM_OUTPUT_NOTHING, PWM_OUTPUT_NOTHING, PWM_OUTPUT_LOW, PWM_OUTPUT_HIGH);\n&/' \
          "$bsp/SampleCode/StdDriver/PWM_PDMA_Capture/main.c" > out/capture-pdma/main.c; main=(out/capture-pdma/main.c) ;;
  spi-pdma) mkdir -p out/spi-pdma; sed 's/TEST_CYCLE *10000/TEST_CYCLE 100/' "$bsp/SampleCode/StdDriver/SPI_PDMA_LoopTest/main.c" > out/spi-pdma/main.c; main=(out/spi-pdma/main.c) ;;
  rtc-no-lxt) mkdir -p out/rtc-no-lxt; sed 's/CLK_EnableXtalRC(CLK_PWRCTL_LXTEN_Msk);//' "$bsp/SampleCode/StdDriver/RTC_Alarm_Wakeup/main.c" > out/rtc-no-lxt/main.c; main=(out/rtc-no-lxt/main.c) ;;
  rtc-display-lirc) mkdir -p out/rtc-display-lirc; sed 's/^ *if(RTC_Open(/    RTC_CLKSRCSEL(1);\n&/' "$bsp/SampleCode/StdDriver/RTC_Time_Display/main.c" > out/rtc-display-lirc/main.c; main=(out/rtc-display-lirc/main.c) ;;
  rtc-wrong-day) mkdir -p out/rtc-wrong-day; sed 's/RTC_SetAlarmDate(2017, 03, 16)/RTC_SetAlarmDate(2017, 03, 15)/' "$bsp/SampleCode/StdDriver/RTC_Alarm_Wakeup/main.c" > out/rtc-wrong-day/main.c; main=(out/rtc-wrong-day/main.c) ;;
  bod-off) mkdir -p out/bod-off; sed 's/^ *SYS_ENABLE_BOD();//' "$bsp/SampleCode/StdDriver/SYS_BODWakeup/main.c" > out/bod-off/main.c; main=(out/bod-off/main.c) ;;
  acmp-divider) mkdir -p out/acmp-divider; sed 's/ACMP_CRV_SEL(ACMP01, 5)/ACMP_CRV_SEL(ACMP01, 6)/' "$bsp/SampleCode/StdDriver/ACMP_Wakeup/main.c" > out/acmp-divider/main.c; main=(out/acmp-divider/main.c) ;;
  acmp-hysteresis) mkdir -p out/acmp-hysteresis; sed 's/ACMP_CTL_HYSTERESIS_DISABLE/ACMP_CTL_HYSTERESIS_ENABLE/' "$bsp/SampleCode/StdDriver/ACMP_CompareVBG/main.c" > out/acmp-hysteresis/main.c; main=(out/acmp-hysteresis/main.c) ;;
  clock) main=(clock.c); small=1 ;;
  clock-no-adjust) main=(-DNO_ADJUST clock.c); small=1 ;;
  clock-no-mask) main=(-DNO_MASK clock.c); small=1 ;;
  cell) main=(cell.c); small=1 ;;
  cell-no-reset) main=(-DNO_RESET cell.c); small=1 ;;
  cell-fixed-3v3) main=(-DFIXED_3V3 cell.c); small=1 ;;
  cell-no-adjust) main=(-DNO_ADJUST cell.c); small=1 ;;
  *) main=("$bsp/SampleCode/StdDriver/$1/main.c") ;;
esac
mkdir -p "out/$1"
script=$device/Source/GCC/gcc_arm_128k.ld startup=$device/Source/GCC/startup_M031Series.S
if [ -n "$own" ]; then script=$own/$1.ld startup=$own/startup_M031Series.S; fi   # part of it runs from RAM
if [ -n "$small" ]; then   # the memory of the smallest part, M031FB0AE: 16 KB and 2 KB
  sed -E 's/(FLASH.*LENGTH = )[^ ]+/\10x4000/; s/(RAM.*LENGTH = )[^ ]+/\10x800/' "$script" > "out/$1/memory.ld"; script=out/$1/memory.ld
fi
"$gcc" -Werror=implicit-function-declaration -mcpu=cortex-m0 -mthumb -Os -g -ffunction-sections -fdata-sections -I"$device/Include" -I"$bsp/Library/StdDriver/inc" -I"$packages/framework-cmsis/CMSIS/Core/Include" \
  -Wl,--gc-sections -Wl,--no-warnings --specs=nano.specs --specs=nosys.specs -T"$script" "$device/Source/system_M031Series.c" \
  "$startup" "$device/Source/GCC/_syscalls.c" "$bsp"/Library/StdDriver/src/*.c "${main[@]}" -o "out/$1/firmware.elf"
