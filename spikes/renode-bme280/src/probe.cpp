// Probe (env probe): register reads of 1..5 bytes, to find what Renode's STM32F4 I2C model supports.
#if defined(TEZGAH_PROBE)
#include <verino.h>
namespace {
constexpr vr::I2cBus kI2c1{1, 1 * 16 + 7, 1 * 16 + 6};
vr::I2c i2c{kI2c1};
vr::I2cDevice dev{i2c, 0x76};
}  // namespace
VR_APP() {
  for (unsigned n = 1; n <= 5; ++n) {
    uint8_t b[5] = {};
    vr::Err e = dev.read_reg(0x88, b, n);
    vr::log::info("TEZGAH probe n=%u err=%d b=%02X %02X %02X %02X %02X", n, int(e), b[0], b[1], b[2], b[3], b[4]);
  }
  for (;;) {}
}
#endif
