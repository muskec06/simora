// CAN node (Verino's can example): says hello, sends a counter on 0x300 every second, answers setpoints on 0x200
// with 0x201. Use the CAN box to be the other node: send id 200, data 2a.
#include <verino.h>
#include <verino_can.h>
#include "pins.h"

vr::Can can{pins::CAN, 500000};

VR_APP() {
  if (can.send(vr::can::Frame(0x100, 1, {0x01})) == vr::Err::Ok) vr::log::info("CAN hello sent");
  can.send(vr::can::Frame(0x7E0, 3, {0x02, 0x01, 0x0C}));   // engine speed, OBD-II style
  vr::can::Frame in;
  for (uint32_t t = vr::millis(); vr::millis() - t < 500;) {
    if (can.receive(in, 10) && in.id == 0x7E8 && in.len >= 5) {
      vr::log::info("CAN rpm %u", unsigned((in.data[3] << 8 | in.data[4]) / 4));
      break;
    }
  }
  vr::Every every{1000};
  uint8_t counter = 0;
  for (;;) {
    if (can.receive(in, 5) && in.id == 0x200 && in.len >= 1) {
      vr::log::info("CAN setpoint %u", unsigned(in.data[0]));
      can.send(vr::can::Frame(0x201, 1, {in.data[0]}));
    }
    if (every) can.send(vr::can::Frame(0x300, 1, {++counter}));
  }
}
