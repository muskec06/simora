// Simora firmware: Verino's Bme280 driver on a BMP280 (id 58h, no humidity) at 0x77.
// Once a second, a forced conversion: "EARLY <t C>" read at once (too soon: the conversion takes about 6.4 ms,
// so a strict model, like the chip, still shows the previous result), then "BMP <t C> <p hPa> <humidity: yes|no>"
// after ready().
#include <verino.h>
#include <bme280.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::I2cBus kI2c{0, 4, 5};
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1: SDA GPIO1_IO17, SCL GPIO1_IO16
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
Bme280 baro{i2c, 0x77};
}  // namespace

VR_APP() {
  if (!vr::begin(baro)) vr::log::fatal("BMP280 missing");
  vr::Every tick{1000};
  for (;;) {
    if (!tick) continue;
    if (!baro.trigger()) continue;
    auto early = baro.read();
    while (!baro.ready()) {
    }
    if (early) vr::log::info("EARLY %.1f", early->temperature_c);
    if (auto m = baro.read())
      vr::log::info("BMP %.1f %.1f %s", m->temperature_c, m->pressure_pa / 100, baro.has_humidity() ? "yes" : "no");
  }
}
