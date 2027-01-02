// Simora firmware: an SHT4x on I2C and a MAX31855 on SPI, read once a second by drivers that report errors: "RH <t> C" or "RH error",
// "TC <t> C" or "TC error" (nothing but zeros or ones on MISO is a fault too). Both begin again after an error, as an app would do it.
#include <verino.h>
#include <sht4x.h>
#include <max31855.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::I2cBus kI2c{0, 4, 5};
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
#elif defined(VR_BACKEND_MCUX)
constexpr vr::I2cBus kI2c{1, 17, 16};   // LPI2C1
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::I2cBus kI2c{0, 32, 33};   // I2C0: SDA PC0, SCL PC1
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::I2cBus kI2c{3, 22, 23};   // SERCOM3: SDA PA22, SCL PA23
#elif defined(VR_BACKEND_NRF52)
constexpr vr::I2cBus kI2c{0, 26, 27};   // TWIM0: SDA P0.26, SCL P0.27
#elif defined(STM32G4xx)
constexpr vr::I2cBus kI2c{1, 1 * 16 + 9, 1 * 16 + 8};   // PB9 SDA, PB8 SCL (I2C1 has no SCL on PB6 here)
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // STM32 I2C1: PB7 SDA, PB6 SCL
#endif
#if defined(VR_BACKEND_MCUX)
// i.MX RT1064 LPSPI1; pad mux is not done yet, so the pin ids only mark the pins (SCK GPIO_SD_B0_00 = GPIO3_IO12 ...).
constexpr vr::SpiBus kSpi{1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15};
constexpr vr::PinId kTcCs = 0 * 32 + 4;           // GPIO1_IO04, GPIO1_IO05
#elif defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::SpiBus kSpi{2, 6, 7, 2};   // SPI2: SCK GPIO6, MOSI GPIO7, MISO GPIO2
constexpr vr::PinId kTcCs = 10;
#elif defined(ESP_PLATFORM)
constexpr vr::SpiBus kSpi{3, 18, 23, 19};   // VSPI: SCK GPIO18, MOSI GPIO23, MISO GPIO19
constexpr vr::PinId kTcCs = 5;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::SpiBus kSpi{0, 2, 0, 1};   // SPI0: SCK PA2, MOSI PA0, MISO PA1
constexpr vr::PinId kTcCs = 3;           // PA3
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::SpiBus kSpi{4, 43, 42, 12};   // SERCOM4: SCK PB11, MOSI PB10, MISO PA12
constexpr vr::PinId kTcCs = 18;           // PA18
#elif defined(VR_BACKEND_NRF52)
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, 1 * 32 + 14};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kTcCs = 1 * 32 + 12;   // P1.12, P1.11
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // SPI1: SCK PA5, MOSI PA7, MISO PA6
constexpr vr::PinId kTcCs = 0 * 16 + 4;          // PA4, PB0
#endif
vr::I2c i2c{kI2c};
vr::Spi spi{kSpi};
Sht4x rh{i2c};
Max31855 tc{spi, kTcCs};
}  // namespace

VR_APP() {
  bool rh_ok = false, tc_ok = false;
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    if (!rh_ok) rh_ok = rh.begin();
    const auto m = rh_ok ? rh.read() : std::nullopt;
    rh_ok = m.has_value();
    if (m) vr::log::info("RH %.1f C", m->temperature_c);
    else vr::log::info("RH error");
    if (!tc_ok) tc_ok = tc.begin();
    const auto t = tc_ok ? tc.read() : std::nullopt;
    tc_ok = t && t->fault == Max31855::Fault::None;
    if (tc_ok) vr::log::info("TC %.2f C", t->thermocouple_c);
    else vr::log::info("TC error");
  }
}
