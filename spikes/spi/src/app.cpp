// Simora S1-03 firmware: two SPI devices on one bus, told apart by chip select.
// At start: the flash's JEDEC ID, then a page program and a read back. Every 250 ms: MCP3008 channel 0
// as "ADC ch0 <raw> <mV>".
#include <verino.h>
#include <mcp3008.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr vr::SpiBus kSpi{2, 6, 7, 2};   // SPI2: SCK GPIO6, MOSI GPIO7, MISO GPIO2
constexpr vr::PinId kFlashCs = 10, kAdcCs = 3;
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::SpiBus kSpi{2, 12, 11, 13};   // FSPI: SCK GPIO12, MOSI GPIO11, MISO GPIO13
constexpr vr::PinId kFlashCs = 10, kAdcCs = 9;
#elif defined(ESP_PLATFORM)
constexpr vr::SpiBus kSpi{3, 18, 23, 19};   // VSPI: SCK GPIO18, MOSI GPIO23, MISO GPIO19
constexpr vr::PinId kFlashCs = 21, kAdcCs = 5;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::SpiBus kSpi{0, 2, 0, 1};   // SPI0: SCK PA2, MOSI PA0, MISO PA1
constexpr vr::PinId kFlashCs = 3, kAdcCs = 4;   // PA3, PA4
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::SpiBus kSpi{4, 43, 42, 12};   // SERCOM4: SCK PB11, MOSI PB10, MISO PA12
constexpr vr::PinId kFlashCs = 18, kAdcCs = 7;   // PA18, PA7
#elif defined(VR_BACKEND_MCUX)
constexpr vr::SpiBus kSpi{1, 76, 78, 79};   // LPSPI1: SCK GPIO3_IO12, MOSI GPIO3_IO14, MISO GPIO3_IO15
constexpr vr::PinId kFlashCs = 4, kAdcCs = 5;   // GPIO1_IO04, GPIO1_IO05
#elif defined(VR_BACKEND_NRF52)
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, 1 * 32 + 14};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kFlashCs = 1 * 32 + 12, kAdcCs = 1 * 32 + 11;   // P1.12, P1.11
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // SPI1: SCK PA5, MOSI PA7, MISO PA6
constexpr vr::PinId kFlashCs = 0 * 16 + 4, kAdcCs = 1 * 16 + 0;     // PA4, PB0
#endif
vr::Spi spi{kSpi};
vr::SpiDevice flash{spi, kFlashCs, vr::mhz(8)};
Mcp3008 adc{spi, kAdcCs};

bool flash_cmd(uint8_t c) { return flash.write(&c, 1) == vr::Err::Ok; }
bool flash_idle() {   // a page program takes up to 3 ms; the part ignores a read until then
  for (int i = 0; i < 10; ++i) {
    uint8_t c = 0x05, status = 0xFF;
    if (flash.write_read(&c, 1, &status, 1) == vr::Err::Ok && !(status & 0x01)) return true;
    vr::delay_ms(1);
  }
  return false;
}
uint8_t g_page[4 + 256], g_sector[4096];   // long transfers: DMA on the ESP32 (two descriptors for 4 KiB)
}  // namespace

VR_APP() {
  uint8_t cmd = 0x9F, id[3] = {};
  if (flash.write_read(&cmd, 1, id, 3) != vr::Err::Ok) vr::log::fatal("SPI flash transfer failed");
  vr::log::info("FLASH id %02x %02x %02x", id[0], id[1], id[2]);

  const uint8_t prog[] = {0x02, 0x00, 0x10, 0x00, 'v', 'r', '!'};
  const uint8_t rd[] = {0x03, 0x00, 0x10, 0x00};
  uint8_t back[3] = {};
  if (flash_cmd(0x06) && flash.write(prog, sizeof prog) == vr::Err::Ok && flash_idle() &&
      flash.write_read(rd, sizeof rd, back, sizeof back) == vr::Err::Ok)
    vr::log::info("FLASH read %c%c%c", back[0], back[1], back[2]);

  // A whole page programmed, then the whole 4 KiB sector read back in one transfer.
  g_page[0] = 0x02, g_page[1] = 0x00, g_page[2] = 0x20, g_page[3] = 0x00;
  for (unsigned i = 0; i < 256; ++i) g_page[4 + i] = uint8_t(i * 7 + 3);
  const uint8_t rd_sector[] = {0x03, 0x00, 0x20, 0x00};
  if (flash_cmd(0x06) && flash.write(g_page, sizeof g_page) == vr::Err::Ok && flash_idle() &&
      flash.write_read(rd_sector, sizeof rd_sector, g_sector, sizeof g_sector) == vr::Err::Ok) {
    uint32_t sum = 0;
    for (uint8_t b : g_sector) sum += b;
    vr::log::info("FLASH sector sum %u", unsigned(sum));
  }

  vr::Every sample{250};
  for (;;) {
    if (!sample) continue;
    if (auto raw = adc.read_raw(0))
      vr::log::info("ADC ch0 %u %u", unsigned(*raw), unsigned(*raw * 3300u / 1024u));
    else
      vr::log::error("ADC read failed");
  }
}
