// Twin for checks/hwcheck_sim.py: the button's interrupt is never enabled (no GPINTEN), so INTA never goes
// low and no KEY line comes. Must fail hwcheck.yaml.
// Otherwise as src/app.cpp: an MCP23017 on I2C with a LED on GPA0 and a push button (to GND) on GPB0; the
// expander's INTA on IO_INT. The button's pin interrupts on change (IOCON.MIRROR: port B on INTA); the firmware
// reads the expander only when INTA is low and prints "KEY down <n>" / "KEY up <n>"; each press toggles the LED.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include <mcp23017.h>
#include "pins.h"

namespace {
constexpr vr::I2cBus kI2c{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL};
vr::I2c i2c{kI2c};
Mcp23017 io{i2c, pins::IO_ADDR};
vr::Pin irq{pins::IO_INT, vr::InputPullup};
}  // namespace

VR_APP() {
  if (!vr::begin(io)) vr::log::fatal("no expander");
  io.mode(pins::LAMP, Mcp23017::Mode::Output);
  io.mode(pins::KEY, Mcp23017::Mode::InputPullup);
  io.interrupt_output(true, false);   // INTA shows port B's interrupts too; push-pull, active low
  bool lamp = false;
  int n = 0;
  for (;;) {
    if (!irq.read()) {
      const uint16_t f = io.flags().value_or(0);
      const uint16_t cap = io.captured().value_or(0xFFFF);   // the port when it changed; clears INTA
      if (f >> pins::KEY & 1) {
        const bool down = !(cap >> pins::KEY & 1);
        if (down) {
          lamp = !lamp;
          io.write(pins::LAMP, lamp);
        }
        vr::log::info("KEY %s %d lamp %d", down ? "down" : "up", down ? ++n : n, int(lamp));
      }
    }
    vr::delay_ms(5);
  }
}
