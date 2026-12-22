// Twin for checks/hwcheck_sim.py: CLK and DIO are swapped, so the chip acknowledges nothing. Must fail hwcheck.yaml.
#include <verino.h>
#include <tm1637.h>
#include "pins.h"

namespace {
Tm1637 disp{pins::CLOCK_DIO, pins::CLOCK_CLK};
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
