// LTE telemetry loop on a Quectel module: register, open the PDP context, GET /ping every second over the
// module's TCP stack, and start again from registration when the network drops (+QIURC "pdpdeact").
// With -DSIM_TLS: the same GET over TLS (port 443, server authentication with the module file UFS:ca.pem).
// With -DSIM_MQTT: publish a counter to tele/count every second over the module's MQTT client and log the
// commands that arrive on cmd/led; after a network loss open, connect and subscribe again.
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
#ifdef SIM_TLS
  if (modem.open_tls(0, 1, "api.simora.test", 443, 10000) != S::Ok) {
#else
  if (modem.open(0, "api.simora.test", 80, 10000) != S::Ok) {
#endif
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
#ifdef SIM_MQTT
bool subscribed_once = false;

bool mqtt_start() {
  if (modem.mqtt_open(0, "broker.simora.test", 1883, 10000) != S::Ok) {
    vr::log::info("mqtt open failed (%d)", modem.last_error());
    return false;
  }
  if (modem.mqtt_connect(0, "pms-1") != S::Ok) {
    vr::log::info("mqtt connect failed (%d)", modem.last_error());
    return false;
  }
#ifdef SIM_BROKEN
  if (subscribed_once) {                                // broken: the new session has no subscription
    vr::log::info("mqtt connected");
    return true;
  }
#endif
  if (modem.mqtt_subscribe(0, "cmd/led", 1) != S::Ok) {
    vr::log::info("mqtt subscribe failed (%d)", modem.last_error());
    return false;
  }
  subscribed_once = true;
  vr::log::info("mqtt connected");
  return true;
}
#endif
}  // namespace

#ifdef SIM_MQTT
VR_APP() {
  if (!modem.begin()) vr::log::fatal("modem does not answer");
  if (modem.sim() != S::Ok) vr::log::fatal("SIM not ready");
  bool up = connect(), mq = false;
  int n = 0;
  for (;;) {
    if (!up || modem.network_lost()) {
      if (up) vr::log::info("network lost, reconnecting");
      mq = false;
      up = connect();
    }
    if (up && !mq) mq = mqtt_start();
    if (mq) {
      char text[16];
      vr::format(text, sizeof text, "n=%d", ++n);
      if (modem.mqtt_publish(0, "tele/count", text) != S::Ok && !modem.mqtt_connected(0)) mq = false;
      const char* topic;
      const char* payload;
      while (modem.mqtt_message(0, &topic, &payload)) vr::log::info("cmd %s: %s", topic, payload);
    }
    vr::delay_ms(1000);
  }
}
#else
VR_APP() {
  if (!modem.begin()) vr::log::fatal("modem does not answer");
  if (modem.sim() != S::Ok) vr::log::fatal("SIM not ready");
#ifdef SIM_TLS
#ifdef SIM_BROKEN
  modem.ssl_config(1, 1, "UFS:old-ca.pem");             // broken: the CA from before the server's certificate changed
#else
  modem.ssl_config(1, 1, "UFS:ca.pem");
#endif
#endif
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
#endif
