// Simora firmware: Verino's LCD1602 driver (HD44780 on a PCF8574 backpack) at 0x27.
// Line 1 "Hello, Simora!", line 2 "count <n>" once a second; the log says "LCD <n>" after each update.
#include <verino.h>
#include <lcd1602.h>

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
Lcd1602 lcd{i2c, 0x27};
}  // namespace

VR_APP() {
  if (!vr::begin(lcd)) vr::log::fatal("LCD missing");
  lcd.print("Hello, Simora!");
  vr::Every tick{1000};
  char line[17];
  for (unsigned n = 0;;) {
    if (!tick) continue;
    vr::format(line, sizeof line, "count %u", n);
    lcd.set_cursor(0, 1);
    lcd.print(line);
    if (n == 3) lcd.backlight(false);
    vr::log::info("LCD %u", n++);
  }
}
