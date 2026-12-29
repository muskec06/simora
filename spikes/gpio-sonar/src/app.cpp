// Simora firmware: Verino's HC-SR04 driver, trigger GPIO4, echo GPIO5 (ESP32, ESP32-C3, ESP32-C6; BlackPill PA4, PA5; RT1064 GPIO1_IO04, IO05).
// Every 200 ms: "SONAR <cm>" with one decimal, or "SONAR none".
// Build: python -m simora build spikes/gpio-sonar -e <esp32|esp32c3> --base --out spikes/gpio-sonar/.pio/build/<env> (BlackPill: pio run -e blackpill)
#include <verino.h>
#include <hcsr04.h>

namespace {
Hcsr04 sonar{4, 5};
}  // namespace

VR_APP() {
  if (!vr::begin(sonar)) vr::log::fatal("HC-SR04 missing");
  vr::Every sample{200};
  for (;;) {
    if (!sample) continue;
    if (auto cm = sonar.read_cm()) vr::log::info("SONAR %.1f", *cm);
    else vr::log::info("SONAR none");
  }
}
