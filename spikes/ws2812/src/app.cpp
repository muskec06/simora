// S2-03: a chain of three WS2812 LEDs on GPIO18 shows red, green, blue, then each colour moves one LED on
// every 500 ms. Logs "RGB frame <n>" after each show().
#include <verino.h>
#include <ws2812.h>

#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32C6)
static constexpr int kLedPin = 6;   // GPIO18/19 are the C3's USB pins
#else
static constexpr int kLedPin = 18;
#endif
Ws2812<3> strip{kLedPin};

VR_APP() {
  if (!vr::begin(strip)) vr::log::fatal("RGB strip missing");
  const Rgb colours[] = {{255, 0, 0}, {0, 255, 0}, {0, 0, 255}};
  vr::Every step{500};
  for (unsigned n = 0;;) {
    if (step) {
      for (unsigned i = 0; i < 3; ++i) strip.set(i, colours[(i + 3 - n % 3) % 3]);
      strip.show();
      vr::log::info("RGB frame %u", n++);
    }
    vr::delay_ms(1);
  }
}
