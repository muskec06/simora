// Simora firmware: ST VL53L0X through Verino's Vl53l0x facade (Pololu driver, unchanged).
// Every half second: "TOF <mm>".
#include <verino.h>
#include <vl53l0x.h>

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
}  // namespace

VR_ARDUINO_WIRE(i2c);

namespace {
Vl53l0x tof{Wire};
}  // namespace

VR_APP() {
  if (!vr::begin(tof)) vr::log::fatal("VL53L0X missing");
  for (;;) {
    vr::delay_ms(500);   // blocks, so the ESP-IDF idle task runs (a busy Every loop trips the task watchdog)
    if (auto m = tof.read()) vr::log::info("TOF %u", unsigned(m->distance_mm));
    else vr::log::error("VL53L0X: no range");
  }
}
