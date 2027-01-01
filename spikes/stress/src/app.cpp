// Simora firmware for `simora stress`: a thermometer and a barometer read twice a second by six kinds of app. Three pins choose one:
//   0 good: says what is wrong and tries again     1 fatal at the first error      2 waits for ever for the sensor
//   3 prints the last value and says nothing       4 gives the sensor up after an error
//   5 (BlackPill, nRF52840) waits for the end of the power when the supply detector warns, as if a sag were always a power cut
#include <verino.h>
#include <bme280.h>
#include <sht4x.h>
#if defined(STM32F4)
#include <stm32f4xx_hal.h>
#elif defined(VR_BACKEND_NRF52)
#include <nrf.h>
#endif

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::I2cBus kI2c{0, 4, 5};
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // STM32 I2C1: PB7 SDA, PB6 SCL
#endif
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::PinId kMode[3] = {0, 1, 3};
#elif defined(ESP_PLATFORM)
constexpr vr::PinId kMode[3] = {25, 26, 27};
#elif defined(VR_BACKEND_NRF52)
constexpr vr::PinId kMode[3] = {3, 4, 28};   // P0.03, P0.04, P0.28
#else
constexpr vr::PinId kMode[3] = {0, 1, 4};    // PA0, PA1, PA4
#endif
vr::I2c i2c{kI2c};
Sht4x sht{i2c};
Bme280 bme{i2c};
vr::Pin m0{kMode[0], vr::InputPulldown}, m1{kMode[1], vr::InputPulldown}, m2{kMode[2], vr::InputPulldown};

void warn_of_the_supply() {
#if defined(STM32F4)
  __HAL_RCC_PWR_CLK_ENABLE();
  PWR_PVDTypeDef d = {};
  d.PVDLevel = PWR_PVDLEVEL_6;
  d.Mode = PWR_PVD_MODE_IT_RISING;
  HAL_PWR_ConfigPVD(&d);
  HAL_PWR_EnablePVD();
  HAL_NVIC_EnableIRQ(PVD_IRQn);
#elif defined(VR_BACKEND_NRF52)
  NRF_POWER->POFCON = POWER_POFCON_POF_Enabled << POWER_POFCON_POF_Pos | POWER_POFCON_THRESHOLD_V28 << POWER_POFCON_THRESHOLD_Pos;
  NRF_POWER->INTENSET = POWER_INTENSET_POFWARN_Msk;
  NVIC_EnableIRQ(POWER_CLOCK_IRQn);
#endif
}
}  // namespace

#if defined(STM32F4)
extern "C" void PVD_IRQHandler() { for (;;) {} }
#elif defined(VR_BACKEND_NRF52)
extern "C" void POWER_CLOCK_IRQHandler() { for (;;) {} }
#endif

VR_APP() {
  vr::delay_ms(50);   // the pins have their levels
  const int mode = m0.read() + 2 * m1.read() + 4 * m2.read();
  vr::log::info("APP %d", mode);
  if (mode == 5) warn_of_the_supply();
  if (!vr::begin(sht, bme)) vr::log::error("a sensor is missing");
  float last = 0;
  bool given_up = false;
  for (;;) {
    vr::delay_ms(500);
    auto t = sht.read();
    if (!t && mode == 1) vr::log::fatal("SHT4x does not answer");
    while (!t && mode == 2) t = sht.read();
    if (!t && mode == 4) given_up = true;
    if (t) last = t->temperature_c;
    if (!given_up) {
      if (t || mode == 3) vr::log::info("TEMP %.1f C", double(last));
      else vr::log::error("SHT4x does not answer, trying again");
    }
    if (const auto p = bme.read()) vr::log::info("PRESSURE %.0f hPa", double(p->pressure_pa / 100));
    else vr::log::error("BME280 does not answer, trying again");
  }
}
