// Blink with a knob: the lamp blinks, and the knob sets how fast, from 10 blinks a second to one in 2 s.
// Pins come from include/pins.h, which the workbench writes from the parts you add.
#include <verino.h>
#include "pins.h"

vr::Pin lamp{pins::LAMP, vr::Output};
vr::AnalogIn knob{pins::KNOB};

VR_APP() {
  bool on = false;
  uint32_t last = 0, told = 0;
  for (;;) {
    const uint32_t raw = knob.read_raw().value_or(0);        // 0 .. 4095
    const uint32_t half_ms = 50 + raw * 950 / 4095;          // half a blink: 50 ms .. 1 s
    if (vr::millis() - last >= half_ms) {
      last = vr::millis();
      on = !on;
      lamp.write(on);
    }
    if (vr::millis() - told >= 1000) {
      told = vr::millis();
      vr::log::info("one blink takes %u ms", unsigned(2 * half_ms));
    }
    vr::delay_ms(5);
  }
}
