# espressif/qemu: firmware built for QIO flash does not start on esp32c3 and esp32s3

To file at https://github.com/espressif/qemu/issues/new (the maintainer files it; status: drafted 2026-12-27).

**Title:** QIO flash mode: GigaDevice quad-enable bit not modelled, dummy bytes of quad reads wrong; esp32s3 PLL_FREQ_SEL names swapped

**Body:**

The esp32, esp32c3 and esp32s3 machines use a gd25qxx flash. Three things stop an Arduino app with the default settings of esp32-c3-devkitm-1 or
esp32-s3-devkitc-1 (flash mode QIO):

1. hw/block/m25p80.c takes WRSR (second byte), WRSR2 (31h) and 35h for `MAN_WINBOND` only. The bootloader logs "Failed to set QIE bit, not enabling QIO mode",
   then `esp_flash_init_default_chip()` fails and the app asserts in `init_flash`.
2. `decode_qio_read_cmd()` waits for four more bytes than the SPI controllers send for `MAN_GIGADEVICE`, and `decode_fast_read_cmd()` for none, so EBh reads (NVS)
   return shifted data, as do 3Bh and 6Bh. hw/ssi/esp32_spi.c sends no dummy bytes at all.
3. include/hw/xtensa/esp32s3_clk.h and include/hw/riscv/esp32c3_clk.h: `FREQ_SEL_PLL_480` is 0 and `_320` is 1; ESP-IDF reads 1 as 480 MHz (clk_tree_ll.h), and
   the register's reset value is 1. `rtc_clk_cpu_freq_get_config()` on an ESP32-S3 at 240 MHz calls `abort()`.

Fix used in Simora: GigaDevice as Winbond for the status registers; one byte of dummies for fast reads and one for QIO (mode bits and four clocks); the constants
exchanged. QIO, QOUT, DIO and DOUT builds then start and keep an NVS counter over a restart on the ESP32 and ESP32-C3, QIO and DIO on the ESP32-S3.
