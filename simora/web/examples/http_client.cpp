// HTTP client (ESP32, ESP32-C3, ESP32-S3): every 2 s the device asks the server for GET /api/led and switches
// the lamp when the answer starts with "on" or "off". In the workbench the server is the session's HTTP stub
// at 10.0.2.100: set the answer of /api/led in the Events panel's stub box (it answers 404 until then).
// On hardware put your server's address in NET_HOST and set VR_WIFI_SSID / VR_WIFI_PASSWORD.
#include <verino.h>
#include <verino_net.h>
#include <cstring>
#include "pins.h"

#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif
#ifndef NET_HOST
#define NET_HOST "10.0.2.100"
#endif

namespace {
vr::Pin lamp{pins::LAMP, vr::Output};

// GET path; the status code, and the first line of the body in `line`.
int get(const char* path, char* line, size_t size) {
  vr::net::Tcp tcp;
  if (tcp.connect(NET_HOST, 80, 3000) != vr::Err::Ok) return -1;
  char req[128];
  vr::format(req, sizeof(req), "GET %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n", path, NET_HOST);
  tcp.write(req);
  static char reply[512];
  size_t n = 0;
  for (const uint32_t t0 = vr::millis(); n < sizeof(reply) - 1 && tcp.connected() && vr::millis() - t0 < 3000;)
    n += tcp.read(reply + n, sizeof(reply) - 1 - n, 100);
  reply[n] = 0;
  int status = 0;   // "HTTP/1.1 200 OK"
  for (const char* p = strchr(reply, ' '); p && *++p >= '0' && *p <= '9';) status = status * 10 + (*p - '0');
  const char* body = strstr(reply, "\r\n\r\n");
  body = body ? body + 4 : "";
  size_t k = strcspn(body, "\r\n");
  k = k < size - 1 ? k : size - 1;
  memcpy(line, body, k);
  line[k] = 0;
  return status;
}
}  // namespace

VR_APP() {
  lamp.begin();
  if (vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}) == vr::Err::Invalid) vr::log::fatal("NET no Wi-Fi name");   // a slow router only takes longer
  vr::Every every{2000};
  for (;;) {
    if (every && vr::net::up()) {
      char line[32];
      const int status = get("/api/led", line, sizeof(line));
      if (status == 200 && (strncmp(line, "on", 2) == 0 || strncmp(line, "off", 3) == 0)) {
        lamp.write(line[1] == 'n');
        vr::log::info("HTTP /api/led: %s", line);
      } else {
        vr::log::info("HTTP /api/led: status %d", status);
      }
    }
    vr::delay_ms(10);
  }
}
