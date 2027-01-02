// Simora firmware: an SHT4x read too early, on purpose. Once a second: measure at high precision (FDh, 8.3 ms at
// most), read at once ("EARLY nack" when the part refuses the read, or "EARLY <raw T>"), then wait 10 ms and read
// again ("LATE <t C>"). A strict model NACKs the early read on every engine, as the chip does.
#include <verino.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::I2cBus kI2c{0, 4, 5};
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
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // STM32 I2C1: PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
constexpr uint8_t kAddr = 0x44;
}  // namespace

VR_APP() {
  if (i2c.begin() != vr::Err::Ok) vr::log::fatal("I2C");
  vr::Every tick{1000};
  for (;;) {
    if (!tick) continue;
    const uint8_t cmd = 0xFD;
    uint8_t b[6];
    if (i2c.write(kAddr, &cmd, 1) != vr::Err::Ok) {
      vr::log::info("NO SHT4x");
      continue;
    }
    if (i2c.read(kAddr, b, 6) != vr::Err::Ok) {
      vr::log::info("EARLY nack");
    } else {
      vr::log::info("EARLY %u", unsigned(b[0] << 8 | b[1]));
    }
    vr::delay_ms(10);
    if (i2c.read(kAddr, b, 6) == vr::Err::Ok) {
      const float t = -45.0f + 175.0f * float(b[0] << 8 | b[1]) / 65535.0f;
      vr::log::info("LATE %.1f", t);
    } else {
      vr::log::info("LATE nack");
    }
  }
}
