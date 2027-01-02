// Simora firmware: Verino's BH1750 (0x23), INA226 (0x40), MCP4725 (0x60) and PCA9685 (0x41) drivers on one I2C bus.
// Once: DAC 1650 mV, EEPROM store of code 1000, PCA9685 channel 0 at 50 % and channel 1 at 1500 us.
// Once a second: "LUX <lx>" and "INA <V> V <mA> mA <mW> mW".
#include <verino.h>
#include <bh1750.h>
#include <ina226.h>
#include <mcp4725.h>
#include <pca9685.h>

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
Bh1750 light{i2c, 0x23};
Ina226 power{i2c, 0x40, 0.1f};
Mcp4725 dac{i2c, 0x60, 3300};
Pca9685 pwm{i2c, 0x41, 50};
}  // namespace

VR_APP() {
  if (!vr::begin(light) || !vr::begin(power) || !vr::begin(dac) || !vr::begin(pwm)) vr::log::fatal("I2C devices missing");
  dac.write_mv(1650);
  vr::log::info(dac.store(1000) ? "DAC eeprom %u" : "DAC store failed", unsigned(dac.eeprom()));
  pwm.set_duty_permille(0, 500);
  pwm.set_pulse_us(1, 1500);
  vr::log::info("PWM prescale %u", unsigned(pwm.prescale()));
  vr::Every sample{1000};
  for (;;) {
    if (!sample || !light.ready()) continue;
    if (auto lx = light.read()) vr::log::info("LUX %.0f", *lx);
    if (auto m = power.read()) vr::log::info("INA %.3f V %.1f mA %.1f mW", m->bus_v, m->current_ma, m->power_mw);
  }
}
