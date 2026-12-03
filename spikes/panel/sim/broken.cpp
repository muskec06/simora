// Twin for checks/hwcheck_sim.py: the quadrature table is mirrored, so clockwise counts down. Must fail hwcheck.yaml.
// Simora S3-04c hardware check: a rotary encoder (EC11 or a KY-040 module) and one common-cathode 7-segment digit
// on the BlackPill. A detent clockwise counts up, anticlockwise down (0..9, wrapping), the push button sets 0;
// the digit shows the count. Prints "DIGIT <n> up|down|reset" on every change and "DIGIT <n>" once a second.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e blackpill -t upload; check: hwcheck.yaml.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pin a{pins::DIAL_A, vr::InputPullup};
vr::Pin b{pins::DIAL_B, vr::InputPullup};
vr::Pin sw{pins::DIAL_SW, vr::InputPullup};
vr::Pin seg[8] = {{pins::DIGIT_A, vr::Output}, {pins::DIGIT_B, vr::Output}, {pins::DIGIT_C, vr::Output},
                  {pins::DIGIT_D, vr::Output}, {pins::DIGIT_E, vr::Output}, {pins::DIGIT_F, vr::Output},
                  {pins::DIGIT_G, vr::Output}, {pins::DIGIT_DP, vr::Output}};
constexpr uint8_t kFont[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};   // bit 0 = a
void show(int d) {
  for (int s = 0; s < 8; ++s) seg[s].write(kFont[d] >> s & 1);
}
// quadrature: index = previous AB << 2 | AB; +1 / -1 per valid transition, a detent is four transitions
constexpr int8_t kStep[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};
}  // namespace

VR_APP() {
  vr::log::info("VR_SELFTEST PANEL PASS");
  int digit = 0, ticks = 0;
  uint8_t ab = uint8_t(a.read() << 1 | b.read());
  bool was_down = false;
  vr::Every second{1000};
  show(digit);
  for (;;) {
    const uint8_t now = uint8_t(a.read() << 1 | b.read());
    if (now != ab) {
      ticks += kStep[ab << 2 | now];
      ab = now;
    }
    const char* what = nullptr;
    if (ticks >= 4) {
      ticks -= 4;
      digit = (digit + 1) % 10;
      what = "up";
    } else if (ticks <= -4) {
      ticks += 4;
      digit = (digit + 9) % 10;
      what = "down";
    }
    const bool down = !sw.read();
    if (down && !was_down) {
      digit = 0;
      ticks = 0;
      what = "reset";
    }
    was_down = down;
    if (what) {
      show(digit);
      vr::log::info("DIGIT %d %s", digit, what);
    }
    if (second) vr::log::info("DIGIT %d", digit);
    vr::delay_ms(1);
  }
}
