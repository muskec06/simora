# Two engines, one answer

Written by `python3 checks/two_engines.py --table docs/two-engines.md`; do not edit. The same firmware file, device models and steps on Espressif's
QEMU and on esp-emulator, two separate programs: "same" means that the scenario passes on both and its twin fails on both at the same step.
Nothing here was compared with real hardware.

| Spike | ESP32 | ESP32-S3 | ESP32-C3 |
|---|---|---|---|
| accel | same | same | same |
| cellular | not on esp-emulator |  | not on esp-emulator |
| chip-setup | not on esp-emulator | not on esp-emulator | not on esp-emulator |
| cold-start | not on esp-emulator | not on esp-emulator | not on esp-emulator |
| data-logger | same |  | same |
| driver-faults | same | same | same |
| expanders | same |  | same |
| faults |  |  | same |
| gpio-dht | same | same | same |
| gpio-ds18b20 | same | same | same |
| gpio-scale | not on esp-emulator | not on esp-emulator | not on esp-emulator |
| gpio-sonar | same | same | same |
| i2c-air | same |  | same |
| i2c-bmp280 | same |  | same |
| i2c-env | same |  | same |
| i2c-imu | same |  | same |
| i2c-io-rtc | same |  | same |
| i2c-lcd | same |  | same |
| i2c-memory | same |  | same |
| i2c-meter | same |  | same |
| i2c-misc | same |  | same |
| i2c-motor | same |  | same |
| i2c-mpu6050 | same |  | same |
| i2c-sht4x-early |  |  | same |
| i2c-vl53l0x | same |  | same |
| long-run | not on esp-emulator | not on esp-emulator | not on esp-emulator |
| lora | same | same | same |
| oled | same |  | same |
| power-cut | same |  | same |
| pwm-hz | same | same | same |
| rfid | same |  | same |
| spi | same | same | same |
| spi-mode | not on esp-emulator | not on esp-emulator | not on esp-emulator |
| spi-tft | not on esp-emulator |  | not on esp-emulator |
| spi-thermo | same |  | same |
| stress |  |  | same |
| touch | same |  | same |
| ws2812 |  | same | same |

- cellular (ESP32): 1 problem(s) in the scenario: services.modem.uart: esp-emu boards have services on UART1
- cellular (ESP32-C3): 1 problem(s) in the scenario: board.buses: services.modem needs the pads of UART1 (e.g. uart1: {tx: GPIO4, rx: GPIO5})
- chip-setup (ESP32): no pads found for i2c0, spi2, spi3
- chip-setup (ESP32-C3), chip-setup (ESP32-S3): no pads found for i2c0, spi2
- cold-start (ESP32), cold-start (ESP32-C3), cold-start (ESP32-S3): esp-emulator starts with RAM of zeros
- gpio-scale (ESP32), gpio-scale (ESP32-C3), gpio-scale (ESP32-S3): 1 problem(s) in the scenario: board.parts.scale: hx711 is clocked faster than esp-emu hands a pin change to a part (2 to 7 us)
- long-run (ESP32), long-run (ESP32-C3), long-run (ESP32-S3): clock: not on esp-emu boards (docs/limits.md)
- spi-mode (ESP32), spi-mode (ESP32-C3), spi-mode (ESP32-S3): esp-emulator does not tell the SPI clock mode
- spi-tft (ESP32): no pads found for spi3
- spi-tft (ESP32-C3): no pads found for spi2
