# Phase 6 / 06 — STM32G4 and C0, i.MX RT1064 in the workbench

**Split** (one session each): 06a STM32G4, 06b STM32C0, 06c i.MX RT1064 in the workbench.

**Goal:** one Nucleo each of G4 and C0 run Verino examples; the RT1064 EVK is a workbench board.

**To do**
- G4, C0: platform from stm32-data, an RCC model each (Renode has none), Verino's AF table and clock tree.
- RT1064: board file with header pins and their source; template; the parts its pins allow.

**Done when:** the template, one I2C and one SPI spike pass on each with failing twins; each board is in the workbench.

**Out of scope:** H7, FDCAN, motor-control timers.
