// A web server on the device (ESP32, ESP32-C3, ESP32-S3): GET /status answers "device ok n=<requests>",
// POST /led with "on" or "off" switches the LED, anything else is 404. Try it from the HTTP box in the Events
// panel. On hardware vr::net::begin() joins Wi-Fi (set VR_WIFI_SSID / VR_WIFI_PASSWORD); in the workbench QEMU's
// Ethernet stands in. From Verino's examples/net_server.
#include <verino.h>
#include <verino_net.h>
#include <cstdlib>
#include <cstring>
#include "pins.h"

#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif

namespace {
vr::Pin led{pins::LED, vr::Output};
vr::net::TcpServer web;
unsigned requests = 0;

void reply(vr::net::Tcp& c, const char* status, const char* body) {
  char head[112];
  vr::format(head, sizeof(head),
             "HTTP/1.1 %s\r\nContent-Type: text/plain\r\nContent-Length: %u\r\nConnection: close\r\n\r\n", status,
             unsigned(strlen(body)));
  c.write(head);
  c.write(body);
}

// Reads the request head and its body (Content-Length); serves it; closes the connection.
void serve(vr::net::Tcp& c) {
  char req[384];
  size_t n = 0;
  req[0] = 0;
  for (uint32_t t0 = vr::millis(); n < sizeof(req) - 1 && vr::millis() - t0 < 2000;) {
    n += c.read(req + n, sizeof(req) - 1 - n, 100);
    req[n] = 0;
    const char* end = strstr(req, "\r\n\r\n");
    if (!end) continue;
    const char* cl = strstr(req, "Content-Length:");
    const size_t want = cl ? size_t(atoi(cl + 15)) : 0;
    if (size_t(req + n - (end + 4)) >= want) break;
  }
  const char* body = strstr(req, "\r\n\r\n");
  body = body ? body + 4 : "";
  ++requests;
  if (strncmp(req, "GET /status ", 12) == 0) {
    char text[32];
    vr::format(text, sizeof(text), "device ok n=%u", requests);
    reply(c, "200 OK", text);
  } else if (strncmp(req, "POST /led ", 10) == 0 && (strncmp(body, "on", 2) == 0 || strncmp(body, "off", 3) == 0)) {
    const bool on = body[1] == 'n';
    led.write(on);
    reply(c, "200 OK", on ? "led on" : "led off");
  } else {
    reply(c, "404 Not Found", "not found");
  }
  char line[64];
  const size_t k = strcspn(req, "\r");
  memcpy(line, req, k < sizeof(line) - 1 ? k : sizeof(line) - 1);
  line[k < sizeof(line) - 1 ? k : sizeof(line) - 1] = 0;
  vr::log::info("NET served %s", line);
  c.close();
}
}  // namespace

VR_APP() {
  led.begin();
  if (vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}) == vr::Err::Invalid) vr::log::fatal("NET no Wi-Fi name");   // a slow router only takes longer
  bool listening = false;
  for (;;) {
    if (!listening && vr::net::up() && web.begin(80) == vr::Err::Ok) {
      listening = true;
      vr::log::info("NET listening on %s:80", vr::net::ip());
    }
    vr::net::Tcp c;
    if (web.accept(c, 50) == vr::Err::Ok) serve(c);
  }
}
