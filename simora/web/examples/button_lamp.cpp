// Button and lamp: each press switches the lamp. A real button bounces, so a press counts when the pin has
// been low for 20 ms. Pins come from include/pins.h, which the workbench writes from the parts you add.
#include <verino.h>
#include "pins.h"

vr::Pin lamp{pins::LAMP, vr::Output};
vr::Pin button{pins::BUTTON, vr::InputPullup};   // pressed = low

VR_APP() {
  bool on = false, pressed = false;
  uint32_t changed = 0;
  vr::log::info("ready: press the button");
  for (;;) {
    const bool low = !button.read();
    if (low == pressed) changed = vr::millis();
    if (vr::millis() - changed >= 20) {          // the new level has held
      pressed = low;
      if (pressed) {
        on = !on;
        lamp.write(on);
        vr::log::info("lamp %s", on ? "on" : "off");
      }
    }
    vr::delay_ms(1);
  }
}
