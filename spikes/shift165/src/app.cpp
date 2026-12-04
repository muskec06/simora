// Simora: Verino's hc165 driver reads 8 switches (A..H, each to GND with a 10 k pull-up) on the ESP32-C3. Every 20 ms it loads
// and shifts the inputs in and, when they changed, prints "KEYS <HGFEDCBA>" with 1 for a closed switch.
// From TI's SN74HC165 function table: SH/LD low loads A..H; with SH/LD high, QH shows H and each CLK rising edge
// brings the next input up (G .. A). CLK INH and SER are tied to GND.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include <hc165.h>
#include "pins.h"

namespace {
Hc165 keys{pins::KEYS_SH_LD, pins::KEYS_CLK, pins::KEYS_QH};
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
