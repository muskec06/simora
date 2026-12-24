// Ethernet MQTT node with a WIZnet W5500 on SPI. DHCP, then the session's broker at 10.0.2.100:1883: the node
// publishes "online" and a counter every 2 s, and switches the lamp on "lamp/set" (payload on / off).
// Publish from the Events panel to try it. Pins come from include/pins.h (the pin solver picks them).
// The same code runs on every board here; on hardware, put your broker's address in MQTT_HOST.
#include <verino.h>
#include <verino_mqtt.h>
#include <verino_net.h>
#include <cstring>
#include "pins.h"

#ifndef MQTT_HOST
#define MQTT_HOST "10.0.2.100"
#endif

namespace {
vr::Spi spi{vr::SpiBus{pins::SPI_PORT, pins::SPI_CLK, pins::SPI_MOSI, pins::SPI_MISO}};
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
  while (vr::net::begin(vr::net::W5500{spi, pins::ETH_CS}) == vr::Err::Invalid) {   // a missing network cable only takes longer
    vr::log::error("NET no W5500, trying again");
    vr::delay_ms(2000);
  }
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
