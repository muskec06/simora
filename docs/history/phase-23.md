# Phase 23 — How fast: CPU speed and bus clocks

| Step | State | Commit |
| --- | --- | --- |
| [01-cpu-speed](../steps/phase-23/01-cpu-speed.md) | done | eea9458 |
| [02-spi-clock-rate](../steps/phase-23/02-spi-clock-rate.md) | done | eea9458 |
| [03-i2c-clock-rate](../steps/phase-23/03-i2c-clock-rate.md) | done | eea9458 |
| [04-wifi-and-ble-together](../steps/phase-23/04-wifi-and-ble-together.md) | done | 1141c75 |
| [05-gate](../steps/phase-23/05-gate.md) | done | 8295a41 (run 51774927148) |

Gate: full run 51774927148 on 8295a41, green at the first attempt: 801 of 801 pairs, 539 part tasks, 289 features and 23 refused, 1804 pin checks.

## Handoff notes

### phase-23/04 — done (1141c75)
- spikes/ble-setup (ESP32-C6, C3, S3 on esp-emulator): name and password over Bluetooth LE, first a wrong one, then online and MQTT; twin with only the wrong one.
- Workbench: vr::ble and vr::net in one app on every ESP32 board (`sdkconfig.net` in the `_ble` builds; the image always fitted). The assistant's tool `phone`
  (connect, write, disconnect), checks `phone` and `phone_seen` (simora/evals.py), task `setup-by-phone` with its broken twin.
- On QEMU the network takes any password: such an app needs the C5 or C6 (docs/network.md).
- Verino ae1e233, 7b1965f: `vr::net::begin(Wifi)` again joins another network. New rows for the gate: `BLE with a network`, `lora-sensor`.
- Run: `python3 -m simora eval --selftest --tasks setup-by-phone`

### phase-23/01, 02 and 03 — done (eea9458)
- 01: `cpu_mips` (simora/stm32gen.py), `board: {mips: n}`: STM32C0 45, G0 60, F103 90, nRF52840 80, the rest 100; measured with a counted loop.
- 02: engines tell the SPI rate ("M <mode> <Hz>", QEMU patch 0019, `spi_rate`), models have `max_hz`; too fast: every bit late. spikes/spi-mode `*-rate`.
- 03: the I2C rate goes with the address ("S <Hz>", patch 0020, `i2c_rate`); too fast: no acknowledge. spikes/i2c-clock on 11 boards.
- `Run.clock_notes()`: hint, workbench events (`note`), the assistant's `clock_notes`; report `spi_clock`, `i2c_clock`.
- Verino b2f6369 `vr::I2c::limit` (0033); verino-drivers f212af4: PCF8574, LCD and SCD4x at 100 kHz. Run: `bash scripts/scenarios.sh i2c-clock spi-mode`
