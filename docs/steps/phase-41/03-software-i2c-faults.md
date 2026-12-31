# Phase 41 / 03 — A software I2C bus that is held

"Holds bus" is not offered for a bus that the firmware drives by hand (39/02), and no part stretches the clock there. Software I2C often waits for SCL without a limit, which is worth finding.

**To do** (simora)
- A part that holds SDA until it gets clocks, and one that stretches SCL for a time, on hand-driven buses of the three engines; `fault` steps, the page's button and `simora run --stress` use them.

**Done when:** a driver with a time limit gets through and one without stands still (twins) on an ESP32-C3, a C6 and a BlackPill.
