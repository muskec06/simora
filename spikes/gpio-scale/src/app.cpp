// Simora firmware: Verino's HX711 driver, PD_SCK GPIO4, DOUT GPIO5 (ESP32, ESP32-C3; BlackPill PA4, PA5).
// Every conversion (10 samples/s): "RAW <code>" and "LOAD <grams> g" for a 5 kg cell of 1.0 mV/V on channel A,
// gain 128; every tenth read asks for gain 64 and prints the next result as "RAW64 <code>". begin() powers the
// chip down and up (PD_SCK high for 80 us), which resets it.
// Build: python -m simora build spikes/gpio-scale -e <esp32|esp32c3> --base --out spikes/gpio-scale/.pio/build/<env> (BlackPill: pio run -e blackpill)
#include <verino.h>
#include <hx711.h>

namespace {
Hx711 scale{4, 5};
constexpr float kRatedMvV = 1.0f, kCapacityG = 5000.0f;
}  // namespace

VR_APP() {
  if (!vr::begin(scale)) vr::log::fatal("HX711 missing");
  vr::log::info("VR_SELFTEST HX711 PASS");
  for (int n = 0;; ++n) {
    const bool ask64 = scale.gain() == Hx711::Gain::a128 && n % 10 == 9;
    scale.set_gain(ask64 ? Hx711::Gain::a64 : Hx711::Gain::a128);
    const bool was64 = scale.gain() == Hx711::Gain::a64;
    auto raw = scale.read();
    if (!raw) {
      vr::log::info("RAW none");
    } else if (was64) {
      vr::log::info("RAW64 %ld", long(*raw));
    } else {
      vr::log::info("RAW %ld", long(*raw));
      vr::log::info("LOAD %.0f g", scale.ratio_mv_v(*raw) / kRatedMvV * kCapacityG);
    }
  }
}
