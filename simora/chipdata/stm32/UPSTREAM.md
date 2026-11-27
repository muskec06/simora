# STM32 chip data

Compact extracts (addresses, register block versions, interrupts, timer pins) of
[embassy-rs/stm32-data-generated](https://github.com/embassy-rs/stm32-data-generated) `data/chips/<CHIP>.json`,
revision 7817193c3561acfc845f01f661f044c0b83c1b86 (the one Verino's AF tables use). Licence: Apache-2.0 or MIT
(derived from ST's CubeMX database). Read by `simora/stm32gen.py`.

Add a chip: download its file at that revision and run `python -m simora.stm32gen --import STM32xxxx.json`.
