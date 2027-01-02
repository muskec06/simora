// Simora firmware: Verino's PCF8574 (0x20), SHT4x (0x44) and SCD4x (0x62) drivers on one I2C bus.
// The expander's pin 0 mirrors pin 7 inverted (a button input drives an LED output).
// Once a second: "SHT <T> C <RH> %"; when the CO2 sensor has a sample (every 5 s): "CO2 <ppm> <T> C <RH> %".
#include <verino.h>
#include <pcf8574.h>
#include <sht4x.h>
#include <scd4x.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::I2cBus kI2c{0, 4, 5};   // I2C0: SDA GPIO4, SCL GPIO5
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
Pcf8574 io{i2c, 0x20};
Sht4x sht{i2c, 0x44};
Scd4x co2{i2c};
}  // namespace

VR_APP() {
  if (!vr::begin(io) || !vr::begin(sht) || !vr::begin(co2)) vr::log::fatal("I2C air sensors missing");
  vr::log::info("SHT serial %08lX", static_cast<unsigned long>(sht.serial()));
  vr::Every sample{1000};
  for (;;) {
    if (auto b = io.read(7)) io.write(0, *b);            // button high -> LED pin high (off), low -> pulled low
    if (co2.ready()) {
      if (auto m = co2.read())
        vr::log::info("CO2 %u %.2f C %.1f %%", unsigned(m->co2_ppm), m->temperature_c, m->humidity_pct);
    }
    if (!sample) continue;
    if (auto m = sht.read()) vr::log::info("SHT %.2f C %.1f %%", m->temperature_c, m->humidity_pct);
    if (auto v = io.read()) vr::log::info("IO %02X", unsigned(*v));
  }
}
