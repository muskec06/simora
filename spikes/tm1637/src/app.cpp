// Simora: Verino's tm1637 driver on a 4-digit display, ESP32-C3. Counts up once a second and prints
// "SHOW <nnnn>"; every fifth step dims the display to the lowest brightness ("DIM"). The driver counts the bytes
// the chip did not acknowledge: on a board that stays 0; the simulator does not answer the ACK (7 a step).
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include <tm1637.h>
#include "pins.h"

namespace {
Tm1637 disp{pins::CLOCK_CLK, pins::CLOCK_DIO};
}  // namespace

VR_APP() {
  if (!vr::begin(disp)) vr::log::fatal("TM1637 missing");
  vr::log::info("VR_SELFTEST TM1637 PASS");
  for (int n = 0;; ++n) {
    const bool dim = n % 5 == 4;
    disp.set_brightness(dim ? 0 : 7);
    disp.show_number(n, true);
    vr::log::info("SHOW %04d%s (no ACK %lu)", n, dim ? " DIM" : "", static_cast<unsigned long>(disp.naks()));
    vr::delay_ms(1000);
  }
}
