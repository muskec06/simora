// Simora firmware: Verino's SHT3x (0x44) and AHT20 (0x38) drivers on one I2C bus.
// Once a second: "SHT <T> C <RH> %" and "AHT <T> C <RH> %".
#include <verino.h>
#include <sht3x.h>
#include <aht20.h>
#if defined(WITH_NET)
#include <verino_net.h>
#include "driver/gpio.h"
#endif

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
Sht3x sht{i2c, 0x44};
Aht20 aht{i2c};
}  // namespace

VR_APP() {
  if (!vr::begin(sht) || !vr::begin(aht)) vr::log::fatal("I2C humidity sensors missing");
#if defined(WITH_NET)
  vr::net::begin({"", ""});
#if defined(SCL_LOST)
  gpio_set_direction(GPIO_NUM_5, GPIO_MODE_OUTPUT);   // as an Ethernet PHY does with its reset
#endif
#endif
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    if (auto m = sht.read()) vr::log::info("SHT %.2f C %.1f %%", m->temperature_c, m->humidity_pct);
    if (auto m = aht.read()) vr::log::info("AHT %.2f C %.1f %%", m->temperature_c, m->humidity_pct);
  }
}
