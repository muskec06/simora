// Simora phase 23/04 firmware: set up over Bluetooth LE, then online over Wi-Fi. The phone writes "wifi <name> <password>"; the device
// answers "joining", then "online <address>" or "failed", and stays reachable for another try. Online it says hello over MQTT.
#include <verino.h>
#include <verino_ble.h>
#include <verino_mqtt.h>
#include <verino_net.h>

#include <cstring>

namespace {
vr::net::Mqtt mqtt;

bool read_line(char* line, size_t size) {
  static size_t len = 0;
  char c;
  while (vr::ble::read(&c, 1)) {
    if (c == '\n') {
      line[len] = 0;
      len = 0;
      return true;
    }
    if (len < size - 1) line[len++] = c;
  }
  return false;
}

void join(char* name) {
  char* password = strchr(name, ' ');
  if (!password) {
    vr::ble::print("say: wifi <name> <password>\n");
    return;
  }
  *password++ = 0;
  vr::ble::print("joining\n");
  if (vr::net::begin({name, password}, 8000) != vr::Err::Ok) {
    vr::log::warn("SETUP failed for %s", name);
    vr::ble::print("failed\n");
    return;
  }
  char text[40];
  vr::format(text, sizeof text, "online %s\n", vr::net::ip());
  vr::ble::print(text);
  vr::net::Mqtt::Options o;
  o.client_id = "setup-demo";
  vr::log::info("SETUP online, MQTT %s", mqtt.connect("10.0.2.100", 1883, o) == vr::Err::Ok ? "ok" : "lost");
  mqtt.publish("verino/setup", "hello");
}
}  // namespace

VR_APP() {
  if (vr::ble::begin("verino-setup") != vr::Err::Ok) vr::log::fatal("BLE did not start");
  char line[100];
  for (;;) {
    if (read_line(line, sizeof line)) {
      if (strncmp(line, "wifi ", 5) == 0) join(line + 5);
    }
    mqtt.poll();
    vr::delay_ms(10);
  }
}
