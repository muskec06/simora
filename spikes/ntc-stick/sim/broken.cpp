// Twin for checks/hwcheck_sim.py: the divider is read the wrong way round, so a warm NTC reads colder. Must fail hwcheck.yaml.
// Simora S3-04c hardware check: a 10 k NTC (beta 3950) and an analog joystick (KY-023) on the ESP32-C3.
// NTC divider: the NTC from 3.3 V to PROBE, 10 k from PROBE to GND. Joystick: VRx STICK_X, VRy STICK_Y,
// SW STICK_SW (to GND when pressed), +5V pin to 3.3 V. Twice a second: "NTC <t> C" and "STICK x <x> y <y> sw <0|1>"
// (x and y in % of 3.3 V). Once each: "NTC WARMER <dt>" when the reading is 3 C above the first one, "STICK RIGHT"
// when x passes 75 %, "STICK PRESS" on the first press.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include <cmath>
#include "pins.h"

namespace {
vr::AnalogIn probe{pins::PROBE};
vr::AnalogIn sx{pins::STICK_X};
vr::AnalogIn sy{pins::STICK_Y};
vr::Pin sw{pins::STICK_SW, vr::InputPullup};

float celsius(float mv) {
  const float r = 10000.0f * mv / (3300.0f - mv);   // wrong: the NTC taken as the resistor to GND
  return 1.0f / (1.0f / 298.15f + std::log(r / 10000.0f) / 3950.0f) - 273.15f;
}
unsigned percent(vr::AnalogIn& in) { return unsigned(in.read_mv().value_or(0) * 100 / 3300); }
}  // namespace

VR_APP() {
  vr::log::info("VR_SELFTEST NTC PASS");
  vr::Every tick{500};
  float first = NAN;
  bool warm = false, right = false, pressed = false;
  for (;;) {
    const unsigned x = percent(sx);
    const bool down = !sw.read();
    if (!right && x > 75) {
      right = true;
      vr::log::info("STICK RIGHT");
    }
    if (!pressed && down) {
      pressed = true;
      vr::log::info("STICK PRESS");
    }
    if (tick) {
      const float mv = float(probe.read_mv().value_or(0));
      if (mv > 0 && mv < 3300) {
        const float t = celsius(mv);
        if (std::isnan(first)) first = t;
        vr::log::info("NTC %.1f C", t);
        if (!warm && t - first >= 3.0f) {
          warm = true;
          vr::log::info("NTC WARMER %.1f", t - first);
        }
      } else {
        vr::log::info("NTC open or shorted (%u mV)", unsigned(mv));
      }
      vr::log::info("STICK x %u y %u sw %d", x, percent(sy), down ? 1 : 0);
    }
    vr::delay_ms(5);
  }
}
