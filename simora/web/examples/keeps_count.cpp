// A meter that keeps its count: each press is a pulse of a water or energy meter. The count lives in RAM and goes to flash only
// when the supply falls: a write for every pulse would wear the flash out. The warning switches the load off first, in the
// interrupt, so that what the capacitor still holds is for the write. Pins come from include/pins.h.
#include <verino.h>
#include <verino_power.h>
#include <verino_settings.h>
#include "pins.h"

vr::Settings cfg{"meter"};
vr::Pin load{pins::LOAD, vr::Output};
vr::Pin pulse{pins::PULSE, vr::InputPullup};   // pressed = low

VR_APP() {
  uint32_t count = cfg.get<uint32_t>("count").value_or(0);
  if (vr::power::warn(2400, [] { load.low(); }) != vr::Err::Ok) vr::log::error("this chip cannot warn");
  vr::log::info("meter starts with %u pulses", unsigned(count));
  load.high();
  bool pressed = false, was_low = false;
  uint32_t changed = 0;
  for (;;) {
    const bool low = !pulse.read();
    if (low == pressed) changed = vr::millis();
    if (vr::millis() - changed >= 20) {          // the new level has held
      pressed = low;
      if (pressed) vr::log::info("pulse %u", unsigned(++count));
    }
    if (vr::power::fell()) {                     // once for each fall
      cfg.set("count", count);
      vr::log::info("the supply falls: %u pulses saved", unsigned(count));
    }
    if (was_low && !vr::power::low()) load.high();   // it is back, and nobody restarted
    was_low = vr::power::low();
    vr::delay_ms(1);
  }
}
