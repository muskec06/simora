// Simora firmware: Verino's Tft driver on an ST7789 240 x 240 module. ESP32-C3: SPI2 SCK GPIO6, MOSI GPIO7,
// CS GPIO10, D/C GPIO2. ESP32: VSPI (SPI3) SCK GPIO18, MOSI GPIO23, CS GPIO5, D/C GPIO2.
// After begin() the screen is black; a red 40 x 40 square at (20, 20); each second "TFT <n>" and, at n = 2,
// a second square (green) at (100, 100).
#include <verino.h>
#include <tft.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3)
constexpr vr::SpiBus kSpi{2, 6, 7, vr::kNoPin};
constexpr vr::PinId kCs = 10;
#else
constexpr vr::SpiBus kSpi{3, 18, 23, vr::kNoPin};
constexpr vr::PinId kCs = 5;
#endif
vr::Spi spi{kSpi};
Tft tft{spi, kCs, 2, Tft::Model::st7789_240x240};
}  // namespace

VR_APP() {
  if (!vr::begin(tft)) vr::log::fatal("TFT missing");
  tft.fill_rect(20, 20, 40, 40, Tft::rgb565(255, 0, 0));
  vr::Every tick{1000};
  for (unsigned n = 0;; ++n) {
    while (!tick) {
    }
    if (n == 2) tft.fill_rect(100, 100, 40, 40, Tft::rgb565(0, 255, 0));
    vr::log::info("TFT %u", n);
  }
}
