// Servo follows a knob: a hobby servo takes a 50 Hz signal whose pulse says the angle, 1 ms to 2 ms for -90 to +90
// degrees. Pins come from include/pins.h, which the workbench writes from the parts you add.
#include <verino.h>
#include "pins.h"

vr::Pwm arm{pins::ARM, 50};
vr::AnalogIn knob{pins::KNOB};

VR_APP() {
  vr::Every move{20}, report{1000};
  uint32_t us = 1500;
  for (;;) {
    if (move) {
      us = 1000 + knob.read_raw().value_or(2048) * 1000u / 4095u;
      arm.set_duty_permille(uint16_t(us / 20));                    // a period is 20 000 us: 20 us are one per mille
    }
    if (report) vr::log::info("pulse %u us, angle %d", unsigned(us), (int(us) - 1500) * 180 / 1000);
    vr::delay_ms(5);
  }
}
