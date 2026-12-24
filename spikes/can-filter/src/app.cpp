// vr::Can's acceptance filter in the controller (Simora 12/02): first standard frames 0x200 to 0x20F only, after the frame 0x20F extended
// frames 0x18FF0000 to 0x18FF00FF only. Every frame that gets through is logged; a burst of four shows that no frame is
// lost. The software filter behind it (Can::accepts) would hide a controller that lets too much through: this shows only that enough gets through.
#include <verino.h>
#include <verino_can.h>

#if defined(STM32G474xx)
vr::Can can{vr::CanBus{1, 12, 11}, 500000};
#else
vr::Can can{vr::CanBus{1, 25, 24}, 500000};
#endif

VR_APP() {
  can.accept(0x200, 0x7F0);
  if (can.begin() != vr::Err::Ok) vr::log::error("no CAN");
  vr::log::info("ready");
  uint32_t n = 0;
  for (vr::can::Frame f;;) {
    if (!can.receive(f, 100)) continue;
    vr::log::info("got %u: %x%s len %u rtr %u", unsigned(++n), unsigned(f.id), f.ext ? "x" : "", unsigned(f.len), unsigned(f.rtr));
    if (f.id == 0x20F && !f.ext) vr::log::info("ext %s", can.accept(0x18FF0000, 0x1FFFFF00, true) == vr::Err::Ok ? "ok" : "failed");
  }
}
