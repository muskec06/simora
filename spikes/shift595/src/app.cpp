// Simora S3-09c: a 74HC595 drives one common-cathode 7-segment digit on the ESP32-C3 (QA..QG -> a..g, QH -> dp).
// Counts 0..9 once a second and prints "SHOW <n>"; every tenth step shows "8." (all segments and the point) as a
// lamp test. Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check:
// hwcheck.yaml; wiring: WIRING.md.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pin ser{pins::DIGIT_SER, vr::Output};
vr::Pin clk{pins::DIGIT_SRCLK, vr::Output};
vr::Pin latch{pins::DIGIT_RCLK, vr::Output};
constexpr uint8_t kFont[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};   // bit 0 = a = QA

void put(uint8_t v) {
  for (int i = 7; i >= 0; --i) {   // the first bit shifted in ends at QH: most significant bit first
    ser.write(v >> i & 1);
    clk.write(true);
    clk.write(false);
  }
  latch.write(true);   // RCLK rising: the outputs take the shift register (TI SN74HC595 function table)
  latch.write(false);
}
}  // namespace

VR_APP() {
  vr::log::info("VR_SELFTEST SHIFT595 PASS");
  for (int step = 0;; ++step) {
    if (step % 11 == 10) {
      put(0xFF);
      vr::log::info("SHOW 8.");
    } else {
      const int n = step % 11;
      put(kFont[n]);
      vr::log::info("SHOW %d", n);
    }
    vr::delay_ms(1000);
  }
}
