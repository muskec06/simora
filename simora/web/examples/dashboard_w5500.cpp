// Live web dashboard over WebSocket (Verino's examples/web_dashboard): the page at / shows the pot voltage and
// the LED, pushed by the device when the pot moves; its On/Off buttons switch the LED over the same WebSocket.
// The page is web/index.html, served gzip-compressed (2.8 KB of HTML, 1.5 KB of flash).
// Run it: the page opens in the Device page tab under the board (a WIZnet W5500 on SPI);
// turn the pot next to the board and watch the value and its trend follow. Pins come from include/pins.h.
#include <verino.h>
#include <verino_net.h>
#define VR_WEB_SOCKETS 3   // pages open at once (a phone and a computer, and a reload); +2 for HTTP, +1 listener: 6 of a W5500's 8 sockets
#include <verino_web.h>

#include "pins.h"
#include "web_assets.h"   // web/index.html (the next tab), gzip-compressed at build time

namespace {

vr::Spi spi{vr::SpiBus{pins::SPI_PORT, pins::SPI_CLK, pins::SPI_MOSI, pins::SPI_MISO}};

vr::Pin led{pins::LED, vr::Output};
vr::AnalogIn pot{pins::POT};
vr::net::WebServer web;
bool led_on = false;
int pot_mv = -1;


void state_json(char* out, size_t n) {
  vr::format(out, n, "{\"mv\":%d,\"led\":%s,\"up\":%u}", pot_mv, led_on ? "true" : "false", unsigned(vr::millis()));
}

void push() {
  char j[64];
  state_json(j, sizeof(j));
  web.broadcast(j);
}

void status(const vr::net::Request&, vr::net::Response& r) {
  char j[64];
  state_json(j, sizeof(j));
  r.send(200, "application/json", j);
}

void on_message(int client, const char* text, size_t n) {
  if (n == 5 && memcmp(text, "led:", 4) == 0 && (text[4] == '0' || text[4] == '1')) {
    led_on = text[4] == '1';
    led.write(led_on);
    vr::log::info("WS client %d: led %s", client, led_on ? "on" : "off");
    push();   // every page sees it now
  } else {
    web.send(client, "{\"error\":\"want led:0 or led:1\"}");
  }
}

void on_event(int client, bool up) {
  vr::log::info("WS client %d %s (%d open)", client, up ? "connected" : "left", web.clients());
  if (up) push();   // the new page gets the state at once
}

}  // namespace

VR_APP() {
  led.begin();
  while (vr::net::begin(vr::net::W5500{spi, pins::ETH_CS}) == vr::Err::Invalid) {   // a missing network cable only takes longer
    vr::log::error("WEB no W5500, trying again");
    vr::delay_ms(2000);
  }
  pot_mv = int(pot.read_mv().value_or(0));   // a page that connects first gets a real value
  web.asset("/", web_assets::index_html_type, web_assets::index_html, sizeof(web_assets::index_html));
  web.on("GET", "/api/status", status);
  web.websocket("/ws", on_message, on_event);
  bool listening = false;
  vr::Every sample{100}, beat{1000};
  for (;;) {
    if (!listening && vr::net::up() && web.begin(80) == vr::Err::Ok) {
      listening = true;
      vr::log::info("WEB open http://%s/", vr::net::ip());
    }
    web.poll();
    if (sample) {
      const int mv = int(pot.read_mv().value_or(0));
      if (pot_mv < 0 || mv - pot_mv >= 20 || pot_mv - mv >= 20) {
        pot_mv = mv;
        push();
      }
    }
    if (beat) push();
    vr::delay_ms(1);
  }
}
