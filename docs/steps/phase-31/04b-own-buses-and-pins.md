# Phase 31 / 04b — The buses and pins of a customer's firmware

**Goal:** a sensor on the bus that the customer's firmware really uses, found by Simora and not by the user.

**To do**
- The engine tells which pins and bus units the firmware set up (direction, pin function, I2C and SPI pads); the page offers those first when a part is added.
- An I2C part goes to the unit and pads the firmware uses, not to the workbench's own; on esp-emulator the pads too. `simora init` writes the pins into its scenario.
- Page cases with twins (the sensor on another address).

**Done when:** a stranger's Arduino project with a sensor runs in the page without a change to its files.
