// Twin for checks/hwcheck_sim.py: rows 1 and 2 are swapped, so 5 reads as 2 and A as B. Must fail hwcheck.yaml.
#include <verino.h>
#include <keypad.h>
#include "pins.h"

namespace {
Keypad4x4 pad{pins::PAD_R2, pins::PAD_R1, pins::PAD_R3, pins::PAD_R4,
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
