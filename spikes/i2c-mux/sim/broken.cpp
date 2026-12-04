// Twin for checks/hwcheck_sim.py: the outside channel stays selected after start, so "IN" reads the outside
// sensor too. Must fail hwcheck.yaml.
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
    const auto in = inside.read();
    const auto out = outside.read();
    if (in && out) vr::log::info("IN %.1f OUT %.1f", in->temperature_c, out->temperature_c);
  }
}
