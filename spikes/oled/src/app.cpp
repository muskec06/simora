// Simora S1-05 firmware: Verino's SSD1306 driver. A greeting on the first line, one second later a large
// "READY" in the middle. Logs "OLED hello" and "OLED ready" after each display() call.
#include <verino.h>
#include <ssd1306.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32S3)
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
Ssd1306 oled{i2c, 0x3C};
}  // namespace

VR_APP() {
  if (!vr::begin(oled)) vr::log::fatal("OLED missing");
  oled.clear();
  oled.set_cursor(0, 0);
  oled.print("Hello Simora");
  if (oled.display()) vr::log::info("OLED hello");
  vr::delay_ms(1000);
  oled.set_text_size(2);
  oled.set_cursor(24, 24);
  oled.print("READY");
  if (oled.display()) vr::log::info("OLED ready");
  for (;;) vr::delay_ms(100);
}
