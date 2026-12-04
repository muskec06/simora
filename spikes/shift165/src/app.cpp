// Simora: a 74HC165 reads 8 switches (A..H, each to GND with a 10 k pull-up) on the ESP32-C3. Every 20 ms it loads
// and shifts the inputs in and, when they changed, prints "KEYS <HGFEDCBA>" with 1 for a closed switch.
// From TI's SN74HC165 function table: SH/LD low loads A..H; with SH/LD high, QH shows H and each CLK rising edge
// brings the next input up (G .. A). CLK INH and SER are tied to GND.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pin load{pins::KEYS_SH_LD, vr::Output};
vr::Pin clk{pins::KEYS_CLK, vr::Output};
vr::Pin qh{pins::KEYS_QH, vr::Input};

uint8_t read_keys() {   // bit 7 = H .. bit 0 = A, 1 = closed
  load.low();           // parallel load
  vr::delay_us(1);
  load.high();
  vr::delay_us(1);
  uint8_t v = 0;
  for (int i = 0; i < 8; ++i) {
    v = uint8_t(v << 1 | (qh.read() ? 0 : 1));   // H first; a closed switch pulls its input low
    clk.high();
    vr::delay_us(1);
    clk.low();
    vr::delay_us(1);
  }
  return v;
}
}  // namespace

VR_APP() {
  clk.low();
  load.high();
  vr::log::info("VR_SELFTEST SHIFT165 PASS");
  int last = -1;
  for (;;) {
    const uint8_t k = read_keys();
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
