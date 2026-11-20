// Light sleep on STM32F4: 500 ms by the RTC timer, then up to 5 s or until the KEY button (PA0, low when
// pressed). Logs why each sleep ended and how long it took by millis(); the LED (PC13) is on while awake.
#include <verino.h>
#include <verino_sleep.h>

namespace {
constexpr vr::PinId kKey = 0, kLed = 2 * 16 + 13;   // PA0, PC13
vr::Pin key{kKey, vr::InputPullup};
vr::Pin led{kLed, vr::Output};
const char* name(vr::sleep::Wake w) {
  return w == vr::sleep::Wake::Timer ? "timer" : w == vr::sleep::Wake::Pin ? "button" : "power-on";
}
}  // namespace

VR_APP() {
  vr::log::info("SLEEP start after %s", name(vr::sleep::reason()));
  for (unsigned n = 0; n < 3; ++n) {
    uint32_t t0 = vr::millis();
    led.write(false);
    vr::sleep::light(n == 0 ? 500 : 5000, kKey, false);
    led.write(true);
    vr::log::info("SLEEP %u ended by %s after %u ms", n, name(vr::sleep::reason()), unsigned(vr::millis() - t0));
    while (!key.read()) vr::delay_ms(10);
  }
  vr::log::info("SLEEP done");
  for (;;) vr::delay_ms(1000);
}
