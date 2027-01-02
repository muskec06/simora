// Simora firmware: a LoRa node with Verino's SX1262 driver. At start "LORA up", then every 3 s it sends "hello <n>" and prints "SENT hello <n> in <ms> ms"
// (measured with micros(), so the end of the packet has to reach the pin at its time). What it receives: "RX <text> <dBm> dBm <dB> dB", answered with
// "ack <text>"; a damaged packet: "BAD <count>"; a radio that
// was unplugged: "NO RADIO", then "LISTENING AGAIN". "sleep" puts the radio to sleep for 300 ms: "AWAKE".
#include <verino.h>
#include <string.h>
#include <sx1262.h>

namespace {
struct Pins { vr::SpiBus spi; vr::PinId cs, busy, dio1, reset; };
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr Pins kPins{{2, 6, 7, 2}, 10, 3, 1, 0};
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr Pins kPins{{2, 12, 11, 13}, 10, 4, 5, 6};
#elif defined(ESP_PLATFORM)
constexpr Pins kPins{{3, 18, 23, 19}, 5, 25, 26, 27};
#elif defined(VR_BACKEND_NUMICRO)
constexpr Pins kPins{{0, 2, 0, 1}, 3, 4, 5, 6};   // SPI0: SCK PA2, MOSI PA0, MISO PA1; PA3, PA4, PA5, PA6
#elif defined(VR_BACKEND_SAMD21)
constexpr Pins kPins{{4, 43, 42, 12}, 18, 7, 6, 21};   // SERCOM4: SCK PB11, MOSI PB10, MISO PA12; PA18, PA7, PA6, PA21
#elif defined(VR_BACKEND_MCUX)   // LPSPI1 on GPIO_SD_B0; GPIO1_IO04 to GPIO1_IO07
constexpr Pins kPins{{1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15}, 4, 5, 6, 7};
#elif defined(VR_BACKEND_NRF52)   // P1.15, P1.13, P1.14; P1.12, P1.11, P1.10, P1.08
constexpr Pins kPins{{3, 32 + 15, 32 + 13, 32 + 14}, 32 + 12, 32 + 11, 32 + 10, 32 + 8};
#else                             // PA5, PA7, PA6; PA4, PB0, PB1, PA8
constexpr Pins kPins{{1, 5, 7, 6}, 4, 16 + 0, 16 + 1, 8};
#endif
vr::Spi spi{kPins.spi};
Sx1262 radio{spi, kPins.cs, kPins.busy, kPins.dio1, kPins.reset};

void send(const char* text) {
  const uint32_t t0 = vr::micros(), limit = radio.air_time_us(strlen(text)) * 2;
  bool ok = radio.start_send(text, strlen(text));
  while (ok && !radio.sent()) ok = vr::micros() - t0 < limit;
  if (ok) vr::log::info("SENT %s in %.1f ms", text, (vr::micros() - t0) / 1000.0);
  else vr::log::error("NOT SENT %s", text);
}
}  // namespace

VR_APP() {
  if (!vr::begin(radio) || !radio.listen()) vr::log::fatal("the radio is missing");
  vr::log::info("LORA up");
  vr::Every hello{3000};
  char text[40];
  uint32_t bad = 0;
  for (unsigned n = 0;;) {
    if (n == 0 || hello) {
      if (!radio.listening()) vr::log::warn(radio.listen() ? "LISTENING AGAIN" : "NO RADIO");   // it lost its power
      vr::format(text, sizeof text, "hello %u", ++n);
      send(text);
    }
    char in[32];
    if (auto p = radio.receive(in, sizeof in - 1)) {
      in[p->size] = 0;
      vr::log::info("RX %s %d dBm %.2f dB", in, p->rssi_dbm, double(p->snr_db));
      if (strcmp(in, "sleep") == 0) {
        const bool slept = radio.sleep();
        vr::delay_ms(300);
        if (slept && radio.listen()) vr::log::info("AWAKE");
      } else {
        vr::format(text, sizeof text, "ack %s", in);
        send(text);
      }
    }
    if (radio.crc_errors() != bad) vr::log::warn("BAD %u", unsigned(bad = radio.crc_errors()));
  }
}
