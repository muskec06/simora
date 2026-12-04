// Simora: Verino's keypad driver on a 4x4 membrane keypad (keys 123A 456B 789C *0#D) on the ESP32. The driver
// drives one row low at a time, reads the columns with the pins' pull-ups and debounces; this prints "KEY <k>"
// when a key goes down.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include <keypad.h>
#include "pins.h"

namespace {
Keypad4x4 pad{pins::PAD_R1, pins::PAD_R2, pins::PAD_R3, pins::PAD_R4,
              pins::PAD_C1, pins::PAD_C2, pins::PAD_C3, pins::PAD_C4};
}  // namespace

VR_APP() {
  if (!vr::begin(pad)) vr::log::fatal("keypad missing");
  vr::log::info("VR_SELFTEST KEYPAD PASS");
  for (;;) {
    if (char k = pad.read()) vr::log::info("KEY %c", k);
    vr::delay_ms(5);
  }
}
