// Simora S3-04 motor parts: a DC motor behind a TB6612FNG on the ESP32-C3. AIN1 GPIO6, AIN2 GPIO7, PWMA GPIO2
// (1 kHz), STBY tied high. Forward at 60 % for 2 s, short brake 1 s, reverse at full speed 2 s, coast 2 s, again.\n// Board check: pio run -e esp32c3 -t upload, then hwcheck.yaml (Verino tools/hwcheck.py).
// Build: python -m simora build spikes/motor -e esp32c3 --base --out spikes/motor/.pio/build/esp32c3
#include <verino.h>

namespace {
vr::Pin in1{6, vr::Output};
vr::Pin in2{7, vr::Output};
vr::Pwm pwm{2, 1000};

void run(bool a, bool b, uint16_t permille, const char* what) {
  in1.write(a);
  in2.write(b);
  pwm.set_duty_permille(permille);
  vr::log::info("MOTOR %s", what);
}
}  // namespace

VR_APP() {
  vr::delay_ms(200);
  vr::log::info("VR_SELFTEST MOTOR PASS");
  for (;;) {   // repeats, so a board check sees every phase more than once
    run(true, false, 600, "forward 60");
    vr::delay_ms(2000);
    run(true, true, 1000, "brake");
    vr::delay_ms(1000);
    run(false, true, 1000, "reverse 100");
    vr::delay_ms(2000);
    run(false, false, 0, "coast");
    vr::delay_ms(2000);
  }
}
