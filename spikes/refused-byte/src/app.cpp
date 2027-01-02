// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora phase 49/02: a part that does not acknowledge a byte in the middle of a write. A MAX17048 resets at the third byte of FE 54 00, before its
// acknowledge: the write ends there, the two bytes after it never reach the part, and the bus works again at once.
#include <verino.h>

namespace {
#if defined(VR_BACKEND_MCUX)        // LPI2C1
vr::I2c i2c{{1, 17, 16}};
#elif defined(VR_BACKEND_NRF52)     // P0.26, P0.27
vr::I2c i2c{{0, 26, 27}};
#elif defined(VR_BACKEND_NUMICRO)   // PC0, PC1
vr::I2c i2c{{0, 32, 33}};
#elif defined(VR_BACKEND_SAMD21)    // SERCOM3: PA22, PA23
vr::I2c i2c{{3, 22, 23}};
#else                               // I2C1: PB7, PB6
vr::I2c i2c{{1, 16 + 7, 16 + 6}};
#endif
const char* word(vr::Err e) { return e == vr::Err::Ok ? "ok" : e == vr::Err::Nack ? "refused" : "another error"; }
}  // namespace

VR_APP() {
  const uint8_t reset[] = {0xFE, 0x54, 0x00, 0x11, 0x22}, plain[] = {0x0C, 0x97, 0x1C};
  const vr::Err a = i2c.write(0x36, reset, sizeof reset);
  const vr::Err b = i2c.write(0x36, plain, sizeof plain);
  const uint8_t reg = 0x0C;
  uint8_t got[2] = {};
  const vr::Err c = i2c.write_read(0x36, &reg, 1, got, 2);
  vr::log::info("reset %s, config %s, read %s %02x%02x", word(a), word(b), word(c), got[0], got[1]);
}
