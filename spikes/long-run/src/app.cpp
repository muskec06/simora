// Simora firmware across the turn of millis() and micros(): "TICK <n>" every 500 ms by vr::Every, "WAIT <ms>" for a delay_ms(100), "US <ms>"
// for 20000 us measured with micros(). "CLOCK64 turns 1": millis64() and micros64() went on over it. With the mode pin high the tick is due when millis() has passed a sum, the usual mistake.
#include <verino.h>

namespace {
#if defined(VR_BACKEND_MCUX)
vr::Pin mode{0 * 32 + 5, vr::InputPulldown};   // GPIO1_IO05
#else
vr::Pin mode{4, vr::InputPulldown};            // PA4, P0.04, GPIO4
#endif
#if defined(ESP_PLATFORM)
constexpr uint32_t kLate = 11;   // delay_ms() ends with a FreeRTOS tick, 10 ms apart in ESP-IDF
#else
constexpr uint32_t kLate = 5;
#endif
}  // namespace

VR_APP() {
  vr::delay_ms(20);   // the pin has its level
  const bool naive = mode.read();
  vr::log::info("START %s, millis %u", naive ? "naive" : "good", unsigned(vr::millis()));
  vr::Every tick{500};
  uint32_t due = vr::millis() + 500, last = vr::millis();
  for (unsigned n = 0;;) {
    if (naive ? vr::millis() > due : bool(tick)) {
      due = vr::millis() + 500;
      const uint32_t now = vr::millis(), gap = now - last;
      last = now;
      if (n++ && (gap < 400 || gap > 600)) vr::log::error("TICK after %u ms", unsigned(gap));
      else vr::log::info("TICK %u", n);
      const uint64_t us64 = vr::micros64(), ms64 = vr::millis64();
      if (ms64 < us64 / 1000 || ms64 - us64 / 1000 > 1 || uint32_t(ms64) - now > 2) vr::log::error("CLOCK64 is not millis()");
      if (n == 10) vr::log::info("CLOCK64 turns %u", unsigned(ms64 >> 32));
      const uint32_t a = vr::millis();
      vr::delay_ms(100);
      const uint32_t b = vr::micros();
      while (vr::micros() - b < 20000u) {}
      const uint32_t took = vr::millis() - a;
      if (took < 119 || took > 120 + kLate) vr::log::error("WAIT took %u ms", unsigned(took));
    }
    vr::delay_ms(5);
  }
}
