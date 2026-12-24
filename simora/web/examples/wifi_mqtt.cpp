// Wi-Fi MQTT node (ESP32, ESP32-C3, ESP32-S3). On hardware vr::net::begin() joins the access point; in the
// workbench QEMU has no radio, so the same call brings up the emulated Ethernet and the session's broker at
// 10.0.2.100:1883 is reached the same way. The node publishes "online" and a counter every 2 s, and switches the
// lamp on "lamp/set" (payload on / off): publish from the Events panel. Pins come from include/pins.h.
// On hardware, set VR_WIFI_SSID / VR_WIFI_PASSWORD and your broker's address in MQTT_HOST.
#include <verino.h>
#include <verino_mqtt.h>
#include <verino_net.h>
#include <cstring>
#include "pins.h"

#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif
#ifndef MQTT_HOST
#define MQTT_HOST "10.0.2.100"
#endif

namespace {
vr::Pin lamp{pins::LAMP, vr::Output};
vr::net::Mqtt mqtt;

void on_message(const char* topic, const uint8_t* data, size_t n) {
  char text[16];
  n = n < sizeof(text) - 1 ? n : sizeof(text) - 1;
  memcpy(text, data, n);
  text[n] = 0;
  const bool on = strcmp(text, "on") == 0;
  lamp.write(on);
  vr::log::info("MQTT %s %s -> lamp %s", topic, text, on ? "on" : "off");
  mqtt.publish("node/lamp", on ? "on" : "off", 1, true);
}

bool connect() {
  vr::net::Mqtt::Options opt;
  opt.client_id = "simora-node";
  opt.will_topic = "node/status";
  opt.will_payload = "offline";
  opt.will_retain = true;
  if (mqtt.connect(MQTT_HOST, 1883, opt) != vr::Err::Ok) return false;
  mqtt.subscribe("lamp/set", 1);
  mqtt.publish("node/status", "online", 1, true);
  vr::log::info("MQTT connected");
  return true;
}
}  // namespace

VR_APP() {
  lamp.begin();
  if (vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}) == vr::Err::Invalid) vr::log::fatal("NET no Wi-Fi name");   // a slow router only takes longer
  mqtt.on_message(on_message);
  connect();
  vr::Every every{2000}, retry{3000};
  unsigned n = 0;
  for (;;) {
    if (mqtt.connected()) {
      if (mqtt.poll() != vr::Err::Ok) vr::log::info("MQTT disconnected");
    } else if (retry && vr::net::up()) {
      connect();
    }
    if (every && mqtt.connected()) {
      char buf[12];
      vr::format(buf, sizeof buf, "%u", ++n);
      mqtt.publish("node/count", buf);
    }
    vr::delay_ms(5);
  }
}
