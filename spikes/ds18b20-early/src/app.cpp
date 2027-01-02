// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora phase 49/03: one temperature from a DS18B20 on GPIO4 (PA4), 1-Wire by hand. The conversion takes 750 ms at 12 bits (data sheet, tCONV);
// With GPIO5 (PA5) low this firmware waits 400 ms only. Read before that, the part answers with the value from before: 85 C after power-up.
#include <verino.h>

namespace {
vr::Pin dq{4, vr::OpenDrain}, hurry{5, vr::InputPullup};

bool reset() {
  dq.low();
  vr::delay_us(500);
  dq.high();
  vr::delay_us(70);
  const bool there = !dq.read();
  vr::delay_us(430);
  return there;
}

bool slot(bool bit) {   // a write of 1 is a read slot too
  vr::NoIrq quiet;
  dq.low();
  vr::delay_us(bit ? 3 : 65);
  dq.high();
  vr::delay_us(9);
  const bool got = dq.read();
  vr::delay_us(bit ? 55 : 5);
  return got;
}

uint8_t byte(uint8_t out) {
  uint8_t in = 0;
  for (int i = 0; i < 8; ++i) in |= uint8_t(slot(out >> i & 1) << i);
  return in;
}
}  // namespace

VR_APP() {
  vr::delay_ms(50);
  if (!reset()) vr::log::fatal("no DS18B20");
  byte(0xCC);
  byte(0x44);
  vr::delay_ms(hurry.read() ? 760 : 400);
  reset();
  byte(0xCC);
  byte(0xBE);
  const uint8_t low = byte(0xFF);
  const int16_t t = int16_t(byte(0xFF) << 8 | low);
  vr::log::info("T %.2f", double(t) / 16);
}
