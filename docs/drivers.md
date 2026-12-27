# Buses through the vendors' own drivers

Made from runs by `python3 checks/vendor_drivers.py`; do not edit. The apps use no Verino. "yes": the driver did the transfer
and the scenario saw the right data in the simulator; nothing here was compared with a real board.

## STM32: ST's HAL

Drivers: STM32Cube of the PlatformIO platform `ststm32`; `HAL_x_...`, `HAL_x_..._IT` and `HAL_x_..._DMA`. Scenarios: spikes/own-stm32/sim/scenario-hal_*.yaml, each with a twin that fails.

| Bus | How | F411 | F103 | C071 | F767 | G071 | G474 | H743 | L476 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| I2C | polled | yes | yes | yes | yes | yes | yes | yes | yes |
| I2C | interrupt | yes | yes | yes | yes | yes | yes | yes | yes |
| I2C | DMA | yes | yes | yes | yes | yes | yes | yes | yes |
| SPI | polled | yes | yes | yes | yes | yes | yes | yes | yes |
| SPI | interrupt | yes | yes | yes | yes | yes | yes | yes | yes |
| SPI | DMA | yes | yes | yes | yes | yes | yes | yes | yes |
| UART | polled | yes | yes | yes | yes | yes | yes | yes | yes |
| UART | interrupt | yes | yes | yes | yes | yes | yes | yes | yes |
| UART | DMA | yes | yes | yes | yes | yes | yes | yes | yes |
| ADC | polled | yes | yes | yes | yes | yes | yes | yes | yes |
| ADC | interrupt | yes | yes | yes | yes | yes | yes | yes | yes |
| ADC | DMA | yes | yes | yes | yes | yes | yes | yes | yes |
| PWM | polled | yes | yes | yes | yes | yes | yes | yes | yes |
| PWM | interrupt | yes | yes | yes | yes | yes | yes | yes | yes |
| PWM | DMA | yes | yes | yes | yes | yes | yes | yes | yes |

- I2C: 24LC256: 16 bytes to a page, asked until it has written, read back.
- SPI: W25Q32: identity, 32 bytes programmed, read back both ways.
- UART: 8 characters received and sent back.
- ADC: one pin; with DMA two pins in turn, circular.
- PWM: TIM1: 25 %, 50 % set in the interrupt, 70 % the last of four widths by DMA.

## ESP32 family: ESP-IDF's drivers

Drivers: ESP-IDF 6.1.1 (`i2c_master`, `spi_master`, `uart`, `esp_adc`, `ledc`). Scenarios: spikes/own-idf/sim/scenario-*.yaml, each with a twin that fails.

| Bus | How | ESP32 | ESP32C3 | ESP32C5 | ESP32C6 | ESP32S3 |
| --- | --- | --- | --- | --- | --- | --- |
| I2C | waits | yes | yes | yes | yes | yes |
| I2C | interrupt, callback or queue | yes | yes | yes | yes | yes |
| SPI | waits | yes | yes | yes | yes | yes |
| SPI | interrupt, callback or queue | yes | yes | yes | yes | yes |
| SPI | DMA | yes | yes | yes | yes | yes |
| UART | waits | yes | yes | yes | yes | yes |
| UART | interrupt, callback or queue | yes | yes | yes | yes | yes |
| ADC | waits | yes | yes | yes | yes | yes |
| ADC | DMA | yes | yes | yes | yes | yes |
| PWM | waits | yes | yes | yes | yes | yes |
| PWM | interrupt, callback or queue | yes | yes | yes | yes | yes |

- I2C: 24LC256: 16 bytes to a page, asked until it has written, read back; waiting, and with a transaction queue and a callback.
- SPI: W25Q32: identity, 32 bytes programmed, read back; `spi_device_polling_transmit`, queued without DMA, queued with DMA.
- UART: 8 characters received and sent back; read with a time limit, and from the driver's event queue.
- ADC: two pins, in millivolts through the calibration (the ESP32-S3 has none in its eFuse here: raw codes); one-shot, and continuous with DMA.
- PWM: 25 % set; faded to 70 % by the unit, whose interrupt calls back.
