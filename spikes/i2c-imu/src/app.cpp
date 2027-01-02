// Simora firmware: Verino's LIS2DW12 (0x19, 2 g) and LSM6DSO (0x6A, 2 g, 250 dps) drivers on one I2C bus.
// Once a second, when a new sample is ready: "ACC <x> <y> <z>" in mg and "IMU <ax> <ay> <az> <gx> <gy> <gz>"
// in mg and milli-degrees per second.
#include <verino.h>
#include <lis2dw12.h>
#include <lsm6dso.h>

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
Lis2dw12 acc{i2c, 0x19};
Lsm6dso imu{i2c, 0x6A};
}  // namespace

VR_APP() {
  if (!vr::begin(acc) || !vr::begin(imu)) vr::log::fatal("I2C motion sensors missing");
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    if (acc.ready())
      if (auto m = acc.read()) vr::log::info("ACC %.0f %.0f %.0f", m->x_mg, m->y_mg, m->z_mg);
    if (imu.ready())
      if (auto m = imu.read())
        vr::log::info("IMU %.0f %.0f %.0f %.0f %.0f %.0f", m->ax_mg, m->ay_mg, m->az_mg, m->gx_mdps, m->gy_mdps,
                      m->gz_mdps);
  }
}
