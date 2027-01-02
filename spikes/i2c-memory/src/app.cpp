// Simora firmware: Verino's EEPROM24 driver with a 24LC256 (0x50) and an MB85RC256V FRAM (0x51) on one I2C bus.
// "EEPROM boot <n>": a counter in the EEPROM's last bytes; the first boot tests both parts ("<part> 100 bytes <t> ms ok")
// and restarts. Later boots store a number twice a second: "SAVE <n> ok", or "lost" when it does not read back.
#include <verino.h>
#include <verino_watchdog.h>
#include <eeprom24.h>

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
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1: SDA GPIO1_IO17, SCL GPIO1_IO16
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7 SDA, PB6 SCL
#endif
vr::I2c i2c{kI2c};
Eeprom24 eeprom{i2c, 0x50};
Eeprom24 fram{i2c, 0x51, Eeprom24::kMb85rc256v};

struct Boot { uint32_t magic, count; };
constexpr uint32_t kMagic = 0x56524E4F, kBootAt = 0x7FF8, kSaveAt = 0x0100;

void test(Eeprom24& m, const char* name) {
  uint8_t b[100];
  for (size_t i = 0; i < sizeof b; ++i) b[i] = uint8_t(i * 7 + 3);
  const uint32_t t0 = vr::millis();
  const bool written = m.write(0x20, b, sizeof b);   // over two page ends
  const uint32_t ms = vr::millis() - t0;
  vr::log::info("%s 100 bytes %u ms %s", name, unsigned(ms), written && m.verify(0x20, b, sizeof b) ? "ok" : "WRONG");
}
}  // namespace

VR_APP() {
  if (!vr::begin(eeprom) || !vr::begin(fram)) vr::log::fatal("I2C memories missing");
  Boot boot{};
  if (!eeprom.read(kBootAt, boot) || boot.magic != kMagic) boot = {kMagic, 0};
  boot.count++;
  if (!eeprom.write(kBootAt, boot)) vr::log::error("EEPROM write failed");
  vr::log::info("EEPROM boot %u", unsigned(boot.count));
  if (boot.count == 1) {
    test(eeprom, "EEPROM");
    test(fram, "FRAM");
    vr::delay_ms(100);
    vr::restart();
  }
  vr::Every save{500};
  uint32_t n = 0;
  for (;;) {
    if (!save) continue;
    ++n;
    const bool ok = eeprom.write(kSaveAt, n) && eeprom.verify(kSaveAt, reinterpret_cast<const uint8_t*>(&n), sizeof n);
    vr::log::info("SAVE %u %s", unsigned(n), ok ? "ok" : "lost");
  }
}
