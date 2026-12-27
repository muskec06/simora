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
