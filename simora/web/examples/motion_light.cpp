// Motion light: a PIR sensor switches the lamp on, but only in the dark, and off 5 s after the last motion.
// The light sensor (an LDR to 3.3 V) gives a higher voltage in more light. Pins come from include/pins.h.
#include <verino.h>
#include "pins.h"

vr::Pin motion{pins::MOTION, vr::Input};
vr::AnalogIn light{pins::LIGHT};
vr::Pin lamp{pins::LAMP, vr::Output};
constexpr uint32_t kStay = 5000;

VR_APP() {
  bool on = false;
  uint32_t last = 0;
  vr::Every report{1000};
  for (;;) {
    const unsigned mv = light.read_mv().value_or(3300);
    if (motion.read() && (on || mv < 1500)) {
      last = vr::millis();
      if (!on) vr::log::info("motion in the dark: lamp on");
      on = true;
    }
    if (on && vr::millis() - last > kStay) {
      on = false;
      vr::log::info("quiet: lamp off");
    }
    lamp.write(on);
    if (report) vr::log::info("light %u mV, lamp %s", mv, on ? "on" : "off");
    vr::delay_ms(10);
  }
}
