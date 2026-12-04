// Twin for checks/hwcheck_sim.py: the select bits go out high bit first, so C1 reads C8 and C2 reads C4.
// Must fail hwcheck.yaml.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pin sel[4] = {{pins::MUX_S0, vr::Output}, {pins::MUX_S1, vr::Output}, {pins::MUX_S2, vr::Output},
                  {pins::MUX_S3, vr::Output}};
vr::AnalogIn sig{pins::MUX_SIG};
}  // namespace

VR_APP() {
  vr::Every tick{1000};
  for (;;) {
    if (!tick) continue;
    for (int ch = 0; ch < 4; ++ch) {
      for (int b = 0; b < 4; ++b) sel[b].write(ch >> (3 - b) & 1);
      vr::delay_us(20);
      vr::log::info("C%d %d", ch, int(sig.read_mv().value_or(-1)));
    }
  }
}
