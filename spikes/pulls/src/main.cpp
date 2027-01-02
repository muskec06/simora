// Two inputs with the chip's own resistors: what they read while nothing drives them, and that a level from outside wins over a resistor.
#include <verino.h>

namespace {
vr::Pin a{PIN_A, vr::InputPullup}, b{PIN_B, vr::InputPullup};

void both(vr::PinMode mode) {
  a.set_mode(mode);
  b.set_mode(mode);
  vr::delay_ms(2);
}
}  // namespace

VR_APP() {
  both(vr::InputPullup);
  const int ua = a.read(), ub = b.read();
#ifdef NO_PULLDOWN   // the chip has none
  const int da = 0, db = 0;
#else
  both(vr::InputPulldown);
  const int da = a.read(), db = b.read();
#endif
  both(vr::InputPullup);
  vr::log::info("PULLS up %d%d down %d%d", ua, ub, da, db);
  while (a.read()) vr::delay_ms(1);
#ifdef NO_PULLDOWN
  const int again = 0;
#else
  both(vr::InputPulldown);
  const int again = b.read();
#endif
  both(vr::InputPullup);
  vr::log::info("pressed, and after both are set up again %d%d, the other %d before", int(a.read()), int(b.read()), again);
  while (!a.read()) vr::delay_ms(1);
  vr::log::info("released %d%d", int(a.read()), int(b.read()));
  for (;;) vr::delay_ms(100);
}
