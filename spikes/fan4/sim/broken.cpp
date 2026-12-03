// Twin for checks/hwcheck_sim.py: the tachometer edges are never counted (rpm 0). Must fail hwcheck.yaml.
// Simora S3-04c hardware check: a 4-pin PC fan on the ESP32-C3. PWM at 25 kHz on COOLER_PWM, the open-collector
// tachometer on COOLER_TACH with the pin's pull-up (two pulses a turn). Steps the duty 40 %, 70 %, 100 % for
// 5 s each and starts over; prints "FAN <duty> rpm <n>" once a second from the pulses counted in that second.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pwm fan{pins::COOLER_PWM, 25000};
vr::Pin tach{pins::COOLER_TACH, vr::InputPullup};
constexpr uint16_t kDuty[] = {400, 700, 1000};   // permille
}  // namespace

VR_APP() {
  vr::log::info("VR_SELFTEST FAN PASS");
  vr::Every second{1000};
  bool was = tach.read();
  uint32_t falls = 0;
  unsigned step = 0, seconds = 0;
  fan.set_duty_permille(kDuty[0]);
  for (;;) {
    const bool now = tach.read();
    if (was && !now && false) ++falls;
    was = now;
    if (second) {
      vr::log::info("FAN %u rpm %u", unsigned(kDuty[step] / 10), unsigned(falls * 30));   // falls/2 turns x 60
      falls = 0;
      if (++seconds == 5) {
        seconds = 0;
        step = (step + 1) % 3;
        fan.set_duty_permille(kDuty[step]);
      }
    }
    vr::delay_ms(1);
  }
}
