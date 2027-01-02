// Simora firmware: Verino's MAX31855 and MAX6675 drivers on one SPI bus, told apart by chip select.
// Once a second: "TC <t> C int <t> C" or "TC fault <mask>" and "K <t> C" or "K open".
#include <verino.h>
#include <max31855.h>
#include <max6675.h>

namespace {
#if defined(VR_BACKEND_NUMICRO)
constexpr vr::SpiBus kSpi{0, 2, 0, 1};   // SPI0: SCK PA2, MOSI PA0, MISO PA1
constexpr vr::PinId kTcCs = 3, kKCs = 4;   // PA3, PA4
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::SpiBus kSpi{4, 43, 42, 12};   // SERCOM4: SCK PB11, MOSI PB10, MISO PA12
constexpr vr::PinId kTcCs = 18, kKCs = 7;   // PA18, PA7
#elif defined(VR_BACKEND_MCUX)
// i.MX RT1064 LPSPI1; pad mux is not done yet, so the pin ids only mark the pins (SCK GPIO_SD_B0_00 = GPIO3_IO12 ...).
constexpr vr::SpiBus kSpi{1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15};
constexpr vr::PinId kTcCs = 0 * 32 + 4, kKCs = 0 * 32 + 5;           // GPIO1_IO04, GPIO1_IO05
#elif defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::SpiBus kSpi{2, 6, 7, 2};   // SPI2: SCK GPIO6, MOSI GPIO7, MISO GPIO2
constexpr vr::PinId kTcCs = 10, kKCs = 3;
#elif defined(ESP_PLATFORM)
constexpr vr::SpiBus kSpi{3, 18, 23, 19};   // VSPI: SCK GPIO18, MOSI GPIO23, MISO GPIO19
constexpr vr::PinId kTcCs = 21, kKCs = 5;
#elif defined(VR_BACKEND_NRF52)
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, 1 * 32 + 14};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kTcCs = 1 * 32 + 12, kKCs = 1 * 32 + 11;   // P1.12, P1.11
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // SPI1: SCK PA5, MOSI PA7, MISO PA6
constexpr vr::PinId kTcCs = 0 * 16 + 4, kKCs = 1 * 16 + 0;          // PA4, PB0
#endif
vr::Spi spi{kSpi};
Max31855 tc{spi, kTcCs};
Max6675 kt{spi, kKCs};
}  // namespace

VR_APP() {
  if (!vr::begin(tc) || !vr::begin(kt)) vr::log::fatal("SPI thermocouple converters missing");
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    if (auto m = tc.read()) {
      if (m->fault == Max31855::Fault::None)
        vr::log::info("TC %.2f C int %.2f C", m->thermocouple_c, m->internal_c);
      else
        vr::log::info("TC fault %u", unsigned(m->fault));
    }
    if (auto t = kt.read()) vr::log::info("K %.2f C", *t);
    else vr::log::info("K open");
  }
}
