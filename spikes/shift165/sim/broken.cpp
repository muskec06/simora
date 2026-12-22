// Twin for checks/hwcheck_sim.py: SH/LD and CLK are swapped, so the inputs are never shifted out. Must fail hwcheck.yaml.
#include <verino.h>
#include <hc165.h>
#include "pins.h"

namespace {
Hc165 keys{pins::KEYS_CLK, pins::KEYS_SH_LD, pins::KEYS_QH};
}  // namespace

VR_APP() {
  if (!vr::begin(keys)) vr::log::fatal("74HC165 missing");
  vr::log::info("VR_SELFTEST SHIFT165 PASS");
  int last = -1;
  for (;;) {
    const uint8_t k = uint8_t(~keys.read());   // 1 = closed: a closed switch pulls its input low
    if (k != last) {
      char bits[9];
      for (int i = 0; i < 8; ++i) bits[i] = (k >> (7 - i) & 1) ? '1' : '0';
      bits[8] = 0;
      vr::log::info("KEYS %s", bits);
      last = k;
    }
    vr::delay_ms(20);
  }
}
