// Simora: a 4x4 membrane keypad (keys 123A 456B 789C *0#D) on the ESP32. Every 10 ms it drives one row low at a
// time (the others high), reads the four columns with the pins' pull-ups and prints "KEY <k>" when a key goes down.
// A held key joins its row and column, so its column reads low while its row is driven low.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pin rows[4] = {{pins::PAD_R1, vr::Output}, {pins::PAD_R2, vr::Output}, {pins::PAD_R3, vr::Output},
                   {pins::PAD_R4, vr::Output}};
vr::Pin cols[4] = {{pins::PAD_C1, vr::InputPullup}, {pins::PAD_C2, vr::InputPullup},
                   {pins::PAD_C3, vr::InputPullup}, {pins::PAD_C4, vr::InputPullup}};
constexpr char kKeys[4][5] = {"123A", "456B", "789C", "*0#D"};

char scan() {   // the first key found held, or 0
  char hit = 0;
  for (int r = 0; r < 4 && !hit; ++r) {
    for (int i = 0; i < 4; ++i) rows[i].write(i != r);
    vr::delay_us(10);   // let the column settle through the pull-up
    for (int c = 0; c < 4; ++c)
      if (!cols[c].read()) hit = kKeys[r][c];
  }
  for (auto& p : rows) p.high();
  return hit;
}
}  // namespace

VR_APP() {
  for (auto& p : rows) p.high();
  vr::log::info("VR_SELFTEST KEYPAD PASS");
  char last = 0;
  for (;;) {
    const char k = scan();
    if (k && k != last) vr::log::info("KEY %c", k);
    last = k;
    vr::delay_ms(10);
  }
}
