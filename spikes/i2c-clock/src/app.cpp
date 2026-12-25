// Simora phase 23/03 firmware: a PCF8574 (0x20, 100 kHz at most) and a BME280 (0x76) on one bus, without their drivers. First at
// Verino's 400 kHz, then at 100 kHz: "<part> <kHz> ok" when the part acknowledged, else "lost".
#include <verino.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::I2cBus kI2c{0, 4, 5};
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
vr::I2cDevice ports{i2c, 0x20}, air{i2c, 0x76};

void ask() {
  const unsigned khz = unsigned(i2c.hz() / 1000);
  const uint8_t all_high = 0xFF;
  uint8_t id = 0;
  vr::log::info("PCF8574 %u kHz %s", khz, ports.write(&all_high, 1) == vr::Err::Ok ? "ok" : "lost");
  vr::delay_ms(250);
  vr::log::info("BME280 %u kHz %s", khz, air.read_reg(0xD0, &id, 1) == vr::Err::Ok && id == 0x60 ? "ok" : "lost");
  vr::delay_ms(250);
}
}  // namespace

VR_APP() {
  ask();
  i2c.limit(vr::khz(100));
  for (;;) ask();
}
