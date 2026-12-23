# STM32 chip data

Compact extracts (addresses, register block versions, interrupts, timer, I2C and SPI pins, clock enable bits of the I2C and SPI units) of
[embassy-rs/stm32-data-generated](https://github.com/embassy-rs/stm32-data-generated) `data/chips/<CHIP>.json`,
revision 7817193c3561acfc845f01f661f044c0b83c1b86 (the one Verino's AF tables use). Licence: Apache-2.0 or MIT
(derived from ST's CubeMX database). Read by `simora/stm32gen.py`.

Add a chip: download its file at that revision, with `data/registers/rcc_<version>.json` of its RCC (F1: also `afio_f1.json`), and run
`python -m simora.stm32gen --import --registers DIR STM32xxxx.json`.
