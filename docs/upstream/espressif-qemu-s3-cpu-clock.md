# ESP32-S3: CCOUNT stays at 40 MHz whatever the CPU clock registers say

To file at https://github.com/espressif/qemu/issues/new (the maintainer files it; status: drafted 2026-12-22).

**Where:** Espressif QEMU esp-develop-9.2.2, `hw/xtensa/esp32s3_clk.c` and `hw/xtensa/esp32s3.c`.

**What happens:** writes to `SYSTEM_CPU_PER_CONF` and `SYSTEM_SYSCLK_CONF` are dropped and nothing updates the cores'
`Clock`, which keeps the 40 MHz of `target/xtensa/core-esp32s3.c`. The ESP32 machine does update it
(`esp32_clk_update`). ESP-IDF sets 160 MHz and tells the ROM so (`ets_update_cpu_frequency`), and every
`esp_rom_delay_us(n)` then takes 4 n us of virtual time.

**Seen with:** a bit-banged 1-Wire master (DS18B20): the 500 us reset pulse is 2 ms long, a 6 us slot is 24 us.

**Fix used here:** simora/engines/qemu-patches/0010-simora-esp32s3-cpu-clock.patch: keep both registers and derive the
clock from them (PLL 80/160/240 MHz, XTAL and RC_FAST through PRE_DIV_CNT + 1). ESP-IDF then switches to the crystal
and back, and waits for `I2C_MST_BBPLL_CAL_DONE` (0x6000E040 bit 24), which has to read 1.
