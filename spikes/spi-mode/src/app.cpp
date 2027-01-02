// Simora phase 22/03 firmware: the same two parts in each of the four SPI clock modes. The flash is asked for its JEDEC ID; the
// MAX31865 gets a value in its configuration register (3-wire bit) and has to give it back. One line per part and mode, "ok" or "bad";
// then both parts in a mode they take, at 16 MHz: too fast for the MAX31865 (5 MHz).
#include <verino.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::SpiBus kSpi{2, 6, 7, 2};   // SPI2: SCK GPIO6, MOSI GPIO7, MISO GPIO2
constexpr vr::PinId kFlashCs = 10, kRtdCs = 3;
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::SpiBus kSpi{2, 12, 11, 13};   // FSPI: SCK GPIO12, MOSI GPIO11, MISO GPIO13
constexpr vr::PinId kFlashCs = 10, kRtdCs = 9;
#elif defined(ESP_PLATFORM)
constexpr vr::SpiBus kSpi{3, 18, 23, 19};   // VSPI: SCK GPIO18, MOSI GPIO23, MISO GPIO19
constexpr vr::PinId kFlashCs = 21, kRtdCs = 5;
#elif defined(VR_BACKEND_MCUX)
constexpr vr::SpiBus kSpi{1, 76, 78, 79};   // LPSPI1: SCK GPIO3_IO12, MOSI GPIO3_IO14, MISO GPIO3_IO15
constexpr vr::PinId kFlashCs = 4, kRtdCs = 5;   // GPIO1_IO04, GPIO1_IO05
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::SpiBus kSpi{0, 2, 0, 1};       // SPI0: SCK PA2, MOSI PA0, MISO PA1
constexpr vr::PinId kFlashCs = 3, kRtdCs = 4;   // PA3, PA4
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::SpiBus kSpi{4, 43, 42, 12};       // SERCOM4: SCK PB11, MOSI PB10, MISO PA12
constexpr vr::PinId kFlashCs = 18, kRtdCs = 7;   // PA18, PA7
#elif defined(VR_BACKEND_NRF52)
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, 1 * 32 + 14};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kFlashCs = 1 * 32 + 12, kRtdCs = 1 * 32 + 11;   // P1.12, P1.11
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // SPI1: SCK PA5, MOSI PA7, MISO PA6
constexpr vr::PinId kFlashCs = 0 * 16 + 4, kRtdCs = 1 * 16 + 0;     // PA4, PB0
#endif
vr::Spi spi{kSpi};

bool flash_ok(vr::SpiMode mode, uint32_t hz = vr::mhz(4)) {
  vr::SpiDevice flash{spi, kFlashCs, hz, mode};
  const uint8_t cmd = 0x9F;
  uint8_t id[3] = {};
  return flash.write_read(&cmd, 1, id, 3) == vr::Err::Ok && id[0] == 0xEF && id[1] == 0x40 && id[2] == 0x16;
}

bool rtd_ok(vr::SpiMode mode, uint8_t value, uint32_t hz = vr::mhz(4)) {
  vr::SpiDevice rtd{spi, kRtdCs, hz, mode};
  const uint8_t set[2] = {0x80, value}, get = 0x00;
  uint8_t back = 0;
  return rtd.write(set, 2) == vr::Err::Ok && rtd.write_read(&get, 1, &back, 1) == vr::Err::Ok && back == value;
}
vr::Pin flash_cs{kFlashCs, vr::Output}, rtd_cs{kRtdCs, vr::Output};
}  // namespace

VR_APP() {
  flash_cs.high(), rtd_cs.high();   // both parts off the bus from the start
  for (;;) {
    for (int m = 0; m < 4; ++m) {
      const auto mode = vr::SpiMode(m);
      vr::log::info("FLASH mode %d %s", m, flash_ok(mode) ? "ok" : "bad");
      vr::log::info("RTD mode %d %s", m, rtd_ok(mode, m & 1 ? 0x10 : 0x01) ? "ok" : "bad");
    }
    vr::log::info("FLASH 16 MHz %s", flash_ok(vr::SpiMode(0), vr::mhz(16)) ? "ok" : "bad");
    vr::log::info("RTD 16 MHz %s", rtd_ok(vr::SpiMode(1), 0x01, vr::mhz(16)) ? "ok" : "bad");
    vr::delay_ms(500);
  }
}
