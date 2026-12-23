# Phase 6 / 05f — nRF52840: the drivers on this board

**Goal:** every driver that runs on the BlackPill has evidence on the nRF52840 too.

**To do**
- `nrf52840_dk` environment, pins (`#elif defined(VR_BACKEND_NRF52)`: I2C `{0, 26, 27}`, SPI `{3, ...}`) and a scenario pair for the
  bus spikes: accel, cellular, expanders, i2c-*, oled, rfid, settings-stress, spi, spi-tft, spi-thermo, touch. Derive the
  scenarios from the `l476` pairs, as gpio-dht, gpio-ds18b20, gpio-scale and gpio-sonar did in 05e.
- Driver evidence for the family `nrf` (checks/driver_evidence.py, checks/hwcheck_sim.py --record) on a verino-drivers branch.

**Done when:** all pairs pass and their twins fail at the intended step; the evidence is on the branch.

**Out of scope:** BLE, USB console, QSPI; Counter, Encoder and AnalogStream on this chip.
