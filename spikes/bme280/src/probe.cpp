// Probe (env probe): register reads of 1..5 bytes, to find what Renode's STM32F4 I2C model supports.
#if defined(SIMORA_PROBE)
#include <verino.h>
namespace {
#if defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c1{0, 21, 22};
#else
constexpr vr::I2cBus kI2c1{1, 1 * 16 + 7, 1 * 16 + 6};
#endif
vr::I2c i2c{kI2c1};
#ifndef PROBE_ADDR
#define PROBE_ADDR 0x76
#define PROBE_REG 0x88
#endif
vr::I2cDevice dev{i2c, PROBE_ADDR};
}  // namespace
VR_APP() {
  for (unsigned n = 1; n <= 5; ++n) {
    uint8_t b[5] = {};
    vr::Err e = dev.read_reg(PROBE_REG, b, n);
    vr::log::info("SIMORA probe n=%u err=%d b=%02X %02X %02X %02X %02X", n, int(e), b[0], b[1], b[2], b[3], b[4]);
  }
  for (;;) {}
}
#endif
