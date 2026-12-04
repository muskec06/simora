// Simora S3-10d hardware check: a CD74HC4067 on 3V3 (EN to GND) with four voltages on C0..C3 (in the simulator:
// part inputs; on the bench: a pot or a divider per channel). Once a second it selects C0..C3 in turn (S0 the low
// bit), waits 20 us and prints "C<n> <mV>" from the ADC on SIG.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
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
      for (int b = 0; b < 4; ++b) sel[b].write(ch >> b & 1);   // S0 is the low bit
      vr::delay_us(20);                                          // let SIG settle
      vr::log::info("C%d %d", ch, int(sig.read_mv().value_or(-1)));
    }
  }
}
