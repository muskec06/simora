// LTE telemetry loop on a Quectel module: register, open the PDP context, GET /ping every second over the
// module's TCP stack, and start again from registration when the network drops (+QIURC "pdpdeact").
#include <verino.h>
#include <quectel.h>
#include <string.h>
#include "pins.h"

namespace {
vr::Uart uart{pins::UART_MODEM, 115200};
Quectel modem{uart};
using S = Quectel::Status;

bool connect() {
  if (modem.network_lost()) modem.deactivate();        // TCP/IP note 2.5.5: deactivate before a new QIACT
  S r = modem.wait_registered(30000);
  if (r != S::Ok) {
    vr::log::info("not registered (%d)", static_cast<int>(r));
    return false;
  }
  modem.set_apn("internet");
  if (modem.activate(20000) != S::Ok) {
    vr::log::info("PDP failed (%d)", modem.last_error());
    return false;
  }
  vr::log::info("online, csq %d", modem.csq());
  return true;
}

bool fetch(int n) {
  if (modem.open(0, "api.simora.test", 80, 10000) != S::Ok) {
    vr::log::info("connect failed (%d)", modem.last_error());
    return false;
  }
  modem.send(0, "GET /ping HTTP/1.0\r\nHost: api.simora.test\r\n\r\n");
  char head[64] = {};
  size_t got = 0;
  for (int i = 0; i < 20 && got < sizeof head - 1; i++) {
    int k = modem.read(0, reinterpret_cast<uint8_t*>(head) + got, sizeof head - 1 - got, 500);
    if (k < 0) break;                                   // closed: the server ends an HTTP/1.0 answer so
    got += static_cast<size_t>(k);
    if (memchr(head, '\r', got)) break;
  }
  modem.close(0);
  char* end = static_cast<char*>(memchr(head, '\r', got));
  if (!end) {
    vr::log::info("reply %d: none", n);
    return false;
  }
  *end = 0;
  vr::log::info("reply %d: %s", n, head);
  return true;
}
}  // namespace

VR_APP() {
  if (!modem.begin()) vr::log::fatal("modem does not answer");
  if (modem.sim() != S::Ok) vr::log::fatal("SIM not ready");
  bool up = connect();
  int n = 0;
  for (;;) {
#ifndef SIM_BROKEN
    if (!up || modem.network_lost()) {
      if (up) vr::log::info("network lost, reconnecting");
      up = connect();
    }
#else
    if (modem.network_lost() && up) {
      vr::log::info("network lost, reconnecting");
      up = false;                                       // broken: never tries again
    }
#endif
    if (up && !fetch(++n) && (modem.network_lost() || modem.registration() != S::Ok)) {
      vr::log::info("network lost, reconnecting");
      up = false;
#ifndef SIM_BROKEN
      continue;
#endif
    }
    vr::delay_ms(1000);
  }
}
