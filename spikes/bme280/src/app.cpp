// Simora S0-02 firmware: Verino's BME280 driver on a BlackPill (I2C1, PB7 SDA / PB6 SCL) under Renode.
// The BME280 is a model in another process (model_server.py). Prints one measurement every 500 ms
// as "SIMORA T=<c> P=<pa> H=<pct>" on the log UART.
#include <verino.h>
#include <bme280.h>

namespace {
#if defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c1{0, 21, 22};                   // ESP32: I2C0, SDA GPIO21, SCL GPIO22
#else
constexpr vr::I2cBus kI2c1{1, 1 * 16 + 7, 1 * 16 + 6};   // SDA PB7, SCL PB6
#endif
vr::I2c i2c{kI2c1};
Bme280 env{i2c, 0x76};
}  // namespace

#if !defined(SIMORA_PROBE)
VR_APP() {
  if (!vr::begin(env)) vr::log::fatal("SIMORA BME280 missing");
  vr::Every sample{500};
  for (;;) {
    if (!sample) continue;
    if (auto m = env.read())
      vr::log::info("SIMORA T=%.2f P=%.0f H=%.1f", m->temperature_c, m->pressure_pa, m->humidity_pct);
    else
      vr::log::error("SIMORA read failed");
  }
}
#endif
