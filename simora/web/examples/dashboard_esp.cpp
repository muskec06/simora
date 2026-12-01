// Live web dashboard over WebSocket (Verino's examples/web_dashboard): the page at / shows the pot voltage and
// the LED, pushed by the device when the pot moves; its On/Off buttons switch the LED over the same WebSocket.
// Run it, then "Open page" in the Events panel's device box (the simulator's Ethernet stands in for Wi-Fi);
// turn the pot in the Parts panel and watch the page follow. Pins come from include/pins.h.
#include <verino.h>
#include <verino_net.h>
#define VR_WEB_SOCKETS 3   // pages open at once (a phone and a computer, and a reload); +2 for HTTP, +1 listener: 6 of a W5500's 8 sockets
#include <verino_web.h>

#include "pins.h"

#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif

namespace {


vr::Pin led{pins::LED, vr::Output};
vr::AnalogIn pot{pins::POT};
vr::net::WebServer web;
bool led_on = false;
int pot_mv = -1;

const char kPage[] = R"html(<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Verino live</title>
<style>body{font:16px system-ui;margin:2em;max-width:30em}.v{font-size:2.4em;font-weight:600}
button{font-size:1em;padding:.5em 1.4em;margin-right:.4em}#st{color:#888}</style></head><body>
<h1>Verino live</h1><p>Pot <span class="v" id="mv">-</span> mV</p>
<p>LED <b id="led">-</b> <button onclick="cmd('led:1')">On</button><button onclick="cmd('led:0')">Off</button></p>
<p id="st">connecting</p>
<script>
let ws;function cmd(c){if(ws&&ws.readyState===1)ws.send(c)}
function open(){ws=new WebSocket('ws://'+location.host+'/ws');
ws.onopen=()=>st.textContent='live';ws.onclose=()=>{st.textContent='reconnecting';setTimeout(open,1000)};
ws.onmessage=e=>{const s=JSON.parse(e.data);mv.textContent=s.mv;led.textContent=s.led?'on':'off';
st.textContent='live, up '+(s.up/1000).toFixed(0)+' s'}}
open();
</script></body></html>)html";

void state_json(char* out, size_t n) {
  vr::format(out, n, "{\"mv\":%d,\"led\":%s,\"up\":%u}", pot_mv, led_on ? "true" : "false", unsigned(vr::millis()));
}

void push() {
  char j[64];
  state_json(j, sizeof(j));
  web.broadcast(j);
}

void page(const vr::net::Request&, vr::net::Response& r) { r.send(200, "text/html", kPage, sizeof(kPage) - 1); }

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
  if (vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}) != vr::Err::Ok) vr::log::fatal("WEB no network");
  pot_mv = int(pot.read_mv().value_or(0));   // a page that connects first gets a real value
  web.on("GET", "/", page);
  web.on("GET", "/api/status", status);
  web.websocket("/ws", on_message, on_event);
  if (web.begin(80) != vr::Err::Ok) vr::log::fatal("WEB cannot listen on 80");
  vr::log::info("WEB open http://%s/", vr::net::ip());

  vr::Every sample{100}, beat{1000};
  for (;;) {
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
