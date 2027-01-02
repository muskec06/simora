// Simora firmware: Verino's Tft driver on an ST7789 240 x 240 module. ESP32-C3: SPI2 SCK GPIO6, MOSI GPIO7,
// CS GPIO10, D/C GPIO2. ESP32: VSPI (SPI3) SCK GPIO18, MOSI GPIO23, CS GPIO5, D/C GPIO2. BlackPill: SPI1 SCK PA5,
// MOSI PA7, CS PA4, D/C PB0.
// After begin() the screen is black; a red 40 x 40 square at (20, 20); each second "TFT <n>" and, at n = 2,
// a second square (green) at (100, 100).
// SPIKE_TFT_ILI9341 (spikes/spi-tft/ili9341): the same on an ILI9341 240 x 320, plus a blue square at (100, 260).
// SPIKE_TFT_EARLY (spikes/spi-tft/early): after begin(), a software reset followed at once (no waits) by sleep out
// and display on, then the red square: a strict model ignores all of it, a lenient one shows the square.
#include <verino.h>
#include <tft.h>
#if __has_include("spike_tft_early.h")
#include "spike_tft_early.h"
#endif
#if __has_include("spike_tft_ili9341.h")
#include "spike_tft_ili9341.h"
#endif

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::SpiBus kSpi{2, 6, 7, vr::kNoPin};
constexpr vr::PinId kCs = 10, kDc = 2;
#elif defined(ESP_PLATFORM)
constexpr vr::SpiBus kSpi{3, 18, 23, vr::kNoPin};
constexpr vr::PinId kCs = 5, kDc = 2;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::SpiBus kSpi{0, 2, 0, vr::kNoPin};   // SPI0: SCK PA2, MOSI PA0
constexpr vr::PinId kCs = 3, kDc = 4;   // PA3, PA4
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::SpiBus kSpi{4, 43, 42, vr::kNoPin};   // SERCOM4: SCK PB11, MOSI PB10
constexpr vr::PinId kCs = 18, kDc = 7;   // PA18, PA7
#elif defined(VR_BACKEND_MCUX)
constexpr vr::SpiBus kSpi{1, 2 * 32 + 12, 2 * 32 + 14, vr::kNoPin};   // LPSPI1: SCK GPIO3_IO12, MOSI GPIO3_IO14
constexpr vr::PinId kCs = 4, kDc = 5;   // GPIO1_IO04, GPIO1_IO05
#elif defined(VR_BACKEND_NRF52)
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, vr::kNoPin};   // SPIM3: SCK P1.15, MOSI P1.13
constexpr vr::PinId kCs = 1 * 32 + 12, kDc = 1 * 32 + 11;   // P1.12, P1.11
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, vr::kNoPin};   // SPI1: SCK PA5, MOSI PA7
constexpr vr::PinId kCs = 0 * 16 + 4, kDc = 1 * 16 + 0;               // PA4, PB0
#endif
vr::Spi spi{kSpi};
#if defined(SPIKE_TFT_ILI9341)
Tft tft{spi, kCs, kDc, Tft::Model::ili9341_240x320};
#else
Tft tft{spi, kCs, kDc, Tft::Model::st7789_240x240};
#endif
#if defined(SPIKE_TFT_EARLY)
vr::Pin raw_cs{kCs, vr::Output}, raw_dc{kDc, vr::Output};
vr::SpiDevice raw{spi, vr::kNoPin, 20000000, vr::SpiMode0};

void raw_command(uint8_t c) {
  raw_dc.low();
  raw_cs.low();
  raw.write(&c, 1);
  raw_cs.high();
  raw_dc.high();
}
#endif
}  // namespace

VR_APP() {
  if (!vr::begin(tft)) vr::log::fatal("TFT missing");
#if defined(SPIKE_TFT_EARLY)
  raw_command(0x01);   // software reset
  raw_command(0x11);   // sleep out: too early (5 ms quiet, 120 ms before sleep out)
  raw_command(0x29);   // display on: too early
#endif
  tft.fill_rect(20, 20, 40, 40, Tft::rgb565(255, 0, 0));
  vr::Every tick{1000};
  for (unsigned n = 0;; ++n) {
    while (!tick) {
    }
    if (n == 2) tft.fill_rect(100, 100, 40, 40, Tft::rgb565(0, 255, 0));
#if defined(SPIKE_TFT_ILI9341)
    if (n == 2) tft.fill_rect(100, 260, 40, 40, Tft::rgb565(0, 0, 255));   // rows 260..299: only on 320 rows
#endif
    vr::log::info("TFT %u", n);
  }
}
