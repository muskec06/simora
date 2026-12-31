# Phase 39 / 02 — A software I2C bus in the workbench

Scenarios and `simora init` know a part on I2C pins that the firmware drives by hand (35/03); the page of an own project does not offer such a bus.

**To do** (simora)
- The part editor offers "by hand" with SDA and SCL when the board has no unit there; the saved project and its scenario carry `pins: {sda, scl}`.
- What the pin scan proposes as such a bus can be taken with one click, as for the units.

**Done when:** spikes/i2c-hand's sketch, opened with `simora app --project`, shows its sensor's value in the browser; the twin with SDA and SCL exchanged does not. In checks/own_page.py.
**Out of scope:** clock stretching, a bus held low.
