# Phase 18 / 01b — A stuck I2C bus on the other boards

**Goal:** `fault: {<part>: stuck}` on the nRF52840, the i.MX RT1064 and the ESP32 family, as 01a has it on STM32.

**To do**
- nRF52840 (Renode): the pins come from TWIM's PSEL registers (NrfSerial.cs); a START on a held bus does not end (no EVENTS_STOPPED, no error),
  SDA reads 0 in GPIO IN.
- i.MX RT1064 (Renode): pads by the IOMUXC mux registers; MSR.BBF and MBF, the unit's pin low timeout flag.
- ESP32, S3, C3 (QEMU): the I2C unit of the patches and the GPIO matrix; the pulses may come from the unit itself (`scl_rst_slv_num` on the S3, C3).
- ESP32-C6 (esp-emulator): the adapter in simora/engines/espemu.py and engines/esp-part/pins.c.

**Done when:** a firmware without recovery stays without the bus and one that sends nine clocks gets it back, or docs/limits.md says why not.

**Result:** nRF52840 and i.MX RT1064 done. ESP32 family: left out. ESP-IDF's I2C master clears a busy bus before each transfer, so Verino has
nothing to add there, and the simulation would need a new QEMU part and a rebuild to show code that is Espressif's (docs/limits.md).

**Out of scope:** Verino's recovery on these boards (02b).
