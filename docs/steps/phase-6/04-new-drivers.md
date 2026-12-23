# Phase 6 / 04 — First group of missing drivers

**Goal:** driver, model, scenario with twin and workbench part for each of: I2C EEPROM/FRAM, an RFID reader, a touch
controller, a DC motor driver chip with a register interface or a current-controlled stepper driver.

**To do**
- One part each; pick by availability and by a public datasheet. Models strict about datasheet timing (T-016).
- Split per part: 04a I2C memory, 04b RFID reader, 04c touch controller, 04d motor driver chip.

**Done when:** each driver is at `sim` on two families, with a failing twin.

**Out of scope:** e-paper, LoRa, energy meters (second group).
