// Simora 6/04b firmware: prints the UID of the card on an MFRC522 when it arrives and "GONE" when it leaves; at start
// how long a read without a card takes (the reader's own timer ends it).
#include <verino.h>
#include <mfrc522.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::SpiBus kSpi{2, 6, 7, 2};   // SPI2: SCK GPIO6, MOSI GPIO7, MISO GPIO2
constexpr vr::PinId kCs = 10;
#elif defined(ESP_PLATFORM)
constexpr vr::SpiBus kSpi{3, 18, 23, 19};   // VSPI: SCK GPIO18, MOSI GPIO23, MISO GPIO19
constexpr vr::PinId kCs = 5;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::SpiBus kSpi{0, 2, 0, 1};   // SPI0: SCK PA2, MOSI PA0, MISO PA1
constexpr vr::PinId kCs = 3;   // PA3
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::SpiBus kSpi{4, 43, 42, 12};   // SERCOM4: SCK PB11, MOSI PB10, MISO PA12
constexpr vr::PinId kCs = 18;   // PA18
#elif defined(VR_BACKEND_MCUX)
constexpr vr::SpiBus kSpi{1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15};   // LPSPI1: SCK GPIO3_IO12, MOSI GPIO3_IO14, MISO GPIO3_IO15
constexpr vr::PinId kCs = 4;   // GPIO1_IO04
#elif defined(VR_BACKEND_NRF52)
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, 1 * 32 + 14};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kCs = 1 * 32 + 12;   // P1.12
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // SPI1: SCK PA5, MOSI PA7, MISO PA6
constexpr vr::PinId kCs = 0 * 16 + 4;                               // PA4
#endif
vr::Spi spi{kSpi};
Mfrc522 reader{spi, kCs};
}  // namespace

VR_APP() {
  if (!vr::begin(reader)) vr::log::fatal("no reader");
  vr::log::info("RFID ready %02x", unsigned(reader.version().value_or(0)));
  const uint32_t t0 = vr::micros();
  if (!reader.read() && reader.result() == Mfrc522::Result::NoCard)
    vr::log::info("NO CARD after %u us", unsigned(vr::micros() - t0));

  std::optional<Mfrc522::Card> on;
  char hex[21];
  for (;;) {
    const auto card = reader.read();
    if (card && (!on || *card != *on))
      vr::log::info("CARD %s atqa %04x sak %02x", card->hex(hex), unsigned(card->atqa), unsigned(card->sak));
    if (!card && reader.result() != Mfrc522::Result::NoCard) {
      vr::log::warn("damaged answer");
    } else {
      if (!card && on) vr::log::info("GONE");
      on = card;
    }
    vr::delay_ms(50);
  }
}
