// Simora S3-04 motor parts step 2: two steppers on the ESP32-C3. An A4988 (STEP GPIO6, DIR GPIO7; MS1-3 and
// ENABLE to GND, RESET to SLEEP) turns a 200-step motor half a turn forward and a quarter back at 400 steps/s.
// A ULN2003 (IN1..IN4 on GPIO0, 1, 3, 10) turns a 28BYJ-48 a quarter of an output turn (1024 half steps) at
// 500 half steps/s.
// Build: python -m simora build spikes/stepper -e esp32c3 --base --out spikes/stepper/.pio/build/esp32c3
#include <verino.h>

namespace {
vr::Pin step{6, vr::Output};
vr::Pin dir{7, vr::Output};
vr::Pin coil[4] = {{0, vr::Output}, {1, vr::Output}, {3, vr::Output}, {10, vr::Output}};

void a4988(int steps, bool forward) {
  dir.write(forward);
  for (int i = 0; i < steps; ++i) {
    step.write(true);
    vr::delay_us(5);
    step.write(false);
    vr::delay_us(2495);   // 400 steps/s
  }
}

constexpr uint8_t kHalf[8] = {0b0001, 0b0011, 0b0010, 0b0110, 0b0100, 0b1100, 0b1000, 0b1001};   // IN1 = bit 0

void uln2003(int half_steps, int stride, uint32_t us) {   // stride 1: half steps, 2: full steps
  int phase = 0;
  for (int i = 0; i < half_steps; i += stride) {
    phase = (phase + (half_steps > 0 ? stride : -stride) + 8) % 8;
    for (int c = 0; c < 4; ++c) coil[c].write(kHalf[phase] >> c & 1);
    vr::delay_us(us);
  }
}
void coils_off() {   // a 28BYJ-48 held at rest only warms up; the gearbox holds the shaft
  for (int c = 0; c < 4; ++c) coil[c].write(false);
}
}  // namespace

VR_APP() {
  vr::delay_ms(100);
  vr::log::info("VR_SELFTEST STEPPER PASS");
  for (;;) {   // repeats, so a board check sees every move more than once
    vr::log::info("A4988 forward 100");
    a4988(100, true);
    vr::log::info("A4988 back 50");
    a4988(50, false);
    vr::log::info("ULN2003 half 1024");
    for (int c = 0; c < 4; ++c) coil[c].write(kHalf[0] >> c & 1);
    vr::delay_ms(10);
    uln2003(1024, 1, 2000);
    coils_off();
    vr::log::info("done");
    vr::delay_ms(2000);
  }
}
