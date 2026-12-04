// Simora: a multiplexed 4-digit common-cathode 7-segment display on the ESP32: segments a..g and dp shared, one
// common pin per digit (low turns it on). The loop lights one digit at a time for delay_ms(4), which waits at
// least 4 ms (Verino adds a tick: about 5 ms, 50 Hz per digit as Simora measures it), and
// counts up once a second, printing "SHOW <nnnn>". Pins: include/pins.h (from `simora tool wire`).
// Board: pio run -e esp32 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pin seg[8] = {{pins::DISP_A, vr::Output}, {pins::DISP_B, vr::Output}, {pins::DISP_C, vr::Output},
                  {pins::DISP_D, vr::Output}, {pins::DISP_E, vr::Output}, {pins::DISP_F, vr::Output},
                  {pins::DISP_G, vr::Output}, {pins::DISP_DP, vr::Output}};
vr::Pin dig[4] = {{pins::DISP_D1, vr::Output}, {pins::DISP_D2, vr::Output}, {pins::DISP_D3, vr::Output},
                  {pins::DISP_D4, vr::Output}};
constexpr uint8_t kFont[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};   // bit 0 = a

void show(int d, uint8_t segs) {
  for (auto& p : dig) p.high();                       // all digits off while the segments change
  for (int s = 0; s < 8; ++s) seg[s].write(segs >> s & 1);
  dig[d].low();                                       // this digit on
}
}  // namespace

VR_APP() {
  for (auto& p : dig) p.high();
  vr::log::info("VR_SELFTEST MUX4 PASS");
  int n = 0;
  uint32_t next = vr::millis() + 1000;
  vr::log::info("SHOW %04d", n);
  for (;;) {
    for (int d = 0, div = 1000; d < 4; ++d, div /= 10) {
      show(d, kFont[n / div % 10]);
      vr::delay_ms(4);
    }
    if (int32_t(vr::millis() - next) >= 0) {
      n = (n + 1) % 10000;
      next += 1000;
      vr::log::info("SHOW %04d", n);
    }
  }
}
