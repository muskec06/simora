// Simora S3-10b hardware check: two SHT3x at 0x44 behind a TCA9548A (0x70), the inside sensor on channel 0 and the
// outside one on channel 1. Every second it selects each channel in turn and prints "IN <C> OUT <C>"; at start it
// also tries the inside sensor with every channel off, which must fail ("closed: 0").
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include <sht3x.h>
#include <tca9548a.h>
#include "pins.h"

namespace {
constexpr vr::I2cBus kI2c{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL};
vr::I2c i2c{kI2c};
Tca9548a mux{i2c, pins::MUX_ADDR};
Sht3x inside{i2c, pins::INSIDE_ADDR};
Sht3x outside{i2c, pins::OUTSIDE_ADDR};
}  // namespace

VR_APP() {
  if (!vr::begin(mux)) vr::log::fatal("no multiplexer");
  vr::log::info("closed: %d", int(inside.begin()));   // every channel off: nothing answers at 0x44
  if (!mux.select(pins::INSIDE_CH) || !vr::begin(inside)) vr::log::fatal("no inside sensor");
  if (!mux.select(pins::OUTSIDE_CH) || !vr::begin(outside)) vr::log::fatal("no outside sensor");
  vr::Every tick{1000};
  for (;;) {
    if (!tick) continue;
    mux.select(pins::INSIDE_CH);
    const auto in = inside.read();
    mux.select(pins::OUTSIDE_CH);
    const auto out = outside.read();
    if (in && out) vr::log::info("IN %.1f OUT %.1f", in->temperature_c, out->temperature_c);
  }
}
