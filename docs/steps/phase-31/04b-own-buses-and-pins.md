# Phase 31 / 04b — The buses and pins of a customer's firmware

**Goal:** a sensor on the bus that the customer's firmware really uses, found by Simora and not by the user.

**To do**
- The engine tells which pins and bus units the firmware set up (direction, pin function, I2C and SPI pads); the page offers those first when a part is added.
- A bus part goes to the unit and pads the firmware uses (I2C, SPI with its chip select, second units), not to the workbench's own; on esp-emulator the pads too.
- Parts of several pins (motor, keypad, HC-SR04, SPI modules) in own mode, now left out of the list.
- Wi-Fi: the network name that the firmware looks for, asked for on the page or read from the firmware; the port that its server uses.
- Page cases with twins (the sensor on another address or bus).

**Done when:** a stranger's Arduino project with a sensor runs in the page without a change to its files.

**Out of scope:** uploading projects to a server (phase 7); writing the page's parts out as a scenario, unless it is small.
