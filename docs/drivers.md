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

## Arduino: one sketch for all

Drivers: the Arduino cores for STM32, ESP32 and nRF5 of PlatformIO, and two libraries of its registry as they are: Adafruit BME280 2.3.0 and Adafruit SSD1306 2.5.18 (with Adafruit GFX and BusIO). Scenarios: spikes/own-arduino/sim/scenario-*.yaml, each with a twin that fails.

| Bus | How | F411 | F103 | ESP32 | ESP32C3 | ESP32C5 | ESP32C6 | ESP32S3 | NRF52840 | C071 | F767 | G071 | G474 | H743 | L476 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| I2C | the core's calls | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| SPI | the core's calls | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| UART | the core's calls | yes | yes | yes | yes | yes | yes | yes | none | yes | yes | yes | yes | yes | yes |
| ADC | the core's calls | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| PWM1 | the core's calls | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| PWM2 | the core's calls | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| BME280 | library | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes |
| SSD1306 | library | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | not built | yes |

- I2C: `Wire`, 24LC256: 16 bytes to a page, asked until it has written, read back.
- SPI: `SPI`, W25Q32: identity, 16 bytes programmed, read back.
- UART: the second UART (`Serial1`): a Modbus RTU meter answers.
- ADC: `analogRead` of two pins; on the ESP32 family also `analogReadMilliVolts` (not on the ESP32-S3, whose eFuse has no calibration here).
- PWM1: `analogWrite(64)`: 25 % at the core's frequency.
- PWM2: `analogWrite(179)`: 70 %.
- BME280: the library reads 23.5 C, 40 % and 1000 hPa, as the scenario set them.
- SSD1306: the library draws a frame, a filled box and three letters; the dots are counted on the display.
- NRF52840, UART: the nRF5 core has one UART, which is the console.
- H743, SSD1306: Adafruit GFX 2.0.1 does not compile for the STM32H7: the core's `portClearRegister()` names `BRR`, a register this line has not.
