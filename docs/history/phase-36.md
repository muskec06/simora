# Phase 36: Verino on the NuMicro M031/M032

### phase-36/01 — done (55e5d64)
- What exists: verino 605ab65: src/backends/numicro.cpp (`Pin`, `Uart`, `Timer`, time, log), numicro_pins.h from tools/update_nuvoton_pins.py (`ROUTES`), families.json "nuvoton", chipdata/nuvoton/m031, chipdata/boards/numaker_m032se.yaml, tools/platformio/numicro; change note 0037.
- Next step will use: `ROUTES` + `pin_route(table, unit, role, unit << 4 | role, pin)` for I2C, SPI and USCI; the `mcuxpresso.cpp` bus locks as pattern; i2c0/1, spi0 and USCI models of 34/06 and 34/07.
- Run: `python3 -m simora run ../verino/examples/timer/sim/scenario-m032se.yaml` (after `pio run -e numaker_m032se`)
- Decision: Simora keeps its copy of the platform (projects without Verino, the wheel); a test keeps both the same.
- Open: 8.8 KB of flash for timer, button and gps: about 3 KB of it is the software floating point of the log formatter's `%f`, there even when no line uses it.

## Steps
