// One app for every family: the LED blinks at 2 Hz on vr::Every (HAL tick), each button press
// (falling edge, Verino's EXTI callback) is logged with its count.
#include <verino.h>

namespace {
#if defined(STM32G0xx)
constexpr const char* kFamily = "G0";
constexpr vr::PinId kLed = 0 * 16 + 5, kBtn = 2 * 16 + 13;   // PA5, PC13
#else
constexpr const char* kFamily = "L1";
constexpr vr::PinId kLed = 1 * 16 + 7, kBtn = 0 * 16 + 0;    // PB7, PA0
#endif
vr::Pin led{kLed, vr::Output};
vr::Pin btn{kBtn, vr::InputPullup};
volatile unsigned g_presses = 0;
}  // namespace

VR_APP() {
  btn.on_falling([] { g_presses = g_presses + 1; });
  vr::log::info("FAM %s ready", kFamily);
  vr::Every blink{250};
  unsigned seen = 0;
  bool on = false;
  for (;;) {
    if (blink) {
      on = !on;
      led.write(on);
    }
    if (g_presses != seen) {
      seen = g_presses;
      vr::log::info("FAM press %u", seen);
    }
  }
}
