// Simora firmware: Verino's MPU-6050 driver at 0x69 (AD0 high), 4 g and 500 dps.
// Once a second: "MPU <ax> <ay> <az> <gx> <gy> <gz> <t>" in mg, milli-degrees per second and degrees C.
#include <verino.h>
#include <mpu6050.h>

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
Mpu6050 imu{i2c, 0x69, Mpu6050::AccelRange::g4, Mpu6050::GyroRange::dps500};
}  // namespace

VR_APP() {
  if (!vr::begin(imu)) vr::log::fatal("MPU-6050 missing");
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    if (auto m = imu.read())
      vr::log::info("MPU %.0f %.0f %.0f %.0f %.0f %.0f %.1f", m->ax_mg, m->ay_mg, m->az_mg, m->gx_mdps, m->gy_mdps,
                    m->gz_mdps, m->temperature_c);
  }
}
