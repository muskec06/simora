// Simora firmware: Verino's ADS1115 (4.096 V range) and INA219 (0.1 ohm shunt) drivers on one I2C bus.
// Once a second: "AIN<n> <mV> mV" for the four inputs and "INA <V> V <mA> mA <mW> mW".
#include <verino.h>
#include <ads1115.h>
#include <ina219.h>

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
Ads1115 adc{i2c, 0x48, Ads1115::Range::mv4096};
Ina219 power{i2c, 0x40, 0.1f};
}  // namespace

VR_APP() {
  if (!vr::begin(adc) || !vr::begin(power)) vr::log::fatal("I2C meters missing");
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    for (uint8_t ch = 0; ch < 4; ++ch)
      if (auto mv = adc.read_mv(ch)) vr::log::info("AIN%u %.0f mV", unsigned(ch), *mv);
    if (auto m = power.read()) vr::log::info("INA %.3f V %.1f mA %.1f mW", m->bus_v, m->current_ma, m->power_mw);
  }
}
