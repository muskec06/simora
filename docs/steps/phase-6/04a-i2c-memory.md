# phase-6/04a — I2C EEPROM and FRAM

**Goal:** the driver `eeprom24` (verino-drivers) for the 24LC256 EEPROM and the MB85RC256V FRAM, their device models,
scenarios with twins on six boards, and both as workbench parts.

**Why these parts:** the most common serial memory with a public datasheet that states page wrap, write cycle and
acknowledge polling (Microchip DS20001203Y), and a FRAM with the same commands and none of these (Fujitsu DS501-00017).

**Done when:** the driver is at `sim` on Xtensa, RISC-V and four STM32 families, each with a failing twin; the models
refuse their address during the write cycle on every engine.

**Out of scope:** parts with one address byte (24C02..24C16), the FRAM's Device ID, endurance.
