// Live web dashboard over WebSocket (Verino's examples/web_dashboard): the page at / shows the pot voltage and
// the LED, pushed by the device when the pot moves; its On/Off buttons switch the LED over the same WebSocket.
// Run it: the page opens in the Device page tab under the board (a WIZnet W5500 on SPI);
// turn the pot next to the board and watch the value and its trend follow. Pins come from include/pins.h.
#include <verino.h>
#include <verino_net.h>
#define VR_WEB_SOCKETS 3   // pages open at once (a phone and a computer, and a reload); +2 for HTTP, +1 listener: 6 of a W5500's 8 sockets
#include <verino_web.h>

#include "pins.h"

namespace {

vr::Spi spi{vr::SpiBus{pins::SPI_PORT, pins::SPI_CLK, pins::SPI_MOSI, pins::SPI_MISO}};

vr::Pin led{pins::LED, vr::Output};
vr::AnalogIn pot{pins::POT};
vr::net::WebServer web;
bool led_on = false;
int pot_mv = -1;

const char kPage[] = R"html(<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Verino live</title><style>:root{color-scheme:light dark;--b:light-dark(#f3f4f6,#111317);--c:light-dark(#fff,#1a1d23);
--m:light-dark(#687080,#8d939d);--l:light-dark(#e2e5e9,#2b3038);--a:#0f9d8c}body{margin:0;font:15px system-ui;background:var(--b)}
main{max-width:26rem;margin:auto;padding:1rem}header,.r{display:flex;align-items:center;justify-content:space-between}
h1{font-size:1rem}#st,.k,p{font-size:.8rem;color:var(--m)}#st:before{content:"● ";color:#d9a43a}#st.on:before{color:#2fb36b}
section{background:var(--c);border:1px solid var(--l);border-radius:12px;padding:1rem;margin-bottom:.8rem}
.n{font-size:2.6rem;font-weight:600;font-variant-numeric:tabular-nums}small{font-size:1rem;color:var(--m)}
.bar{height:6px;border-radius:3px;background:var(--l);margin:.5rem 0}.bar i{display:block;height:100%;width:0;border-radius:3px;background:var(--a);transition:width .3s}
svg{width:100%;height:3rem}polyline{fill:none;stroke:var(--a);stroke-width:1.5;vector-effect:non-scaling-stroke}
button{all:unset;width:52px;height:28px;border-radius:14px;background:var(--l);cursor:pointer;transition:.2s}
button:after{content:"";display:block;width:22px;height:22px;margin:3px;border-radius:50%;background:#fff;box-shadow:0 1px 3px #0005;transition:.2s}
[aria-checked=true]{background:var(--a)}[aria-checked=true]:after{transform:translateX(24px)}button:focus-visible{outline:2px solid var(--a)}
.off section{opacity:.5}a{color:inherit}</style></head><body><main id="m" class="off">
<header><h1>Verino live</h1><span id="st">connecting</span></header>
<section><div class="k">Potentiometer</div><div class="n"><span id="mv">-</span> <small>mV</small></div><div class="bar"><i id="bar"></i></div>
<svg viewBox="0 0 59 100" preserveAspectRatio="none"><polyline id="ln"/></svg></section>
<section class="r"><div><div class="k">LED</div><b id="led">-</b></div><button id="sw" role="switch" aria-checked="false" aria-label="LED" onclick="cmd()"></button></section>
<p>JSON: <a href="/api/status">/api/status</a></p></main><script>
let ws,h=[];function cmd(){if(ws&&ws.readyState===1)ws.send('led:'+(sw.ariaChecked==='true'?0:1))}
function open(){ws=new WebSocket('ws://'+location.host+'/ws');ws.onopen=()=>{m.className='';st.className='on';st.textContent='live'};
ws.onclose=()=>{m.className='off';st.className='';st.textContent='reconnecting';setTimeout(open,1000)};
ws.onmessage=e=>{const s=JSON.parse(e.data),p=Math.min(100,s.mv/33);mv.textContent=s.mv;bar.style.width=p+'%';
h.push(100-p);if(h.length>60)h.shift();ln.setAttribute('points',h.map((v,i)=>i+60-h.length+','+v).join(' '));
led.textContent=s.led?'On':'Off';sw.ariaChecked=s.led;st.textContent='live, up '+(s.up/1000|0)+' s'}}
open()</script></body></html>)html";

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
  if (vr::net::begin(vr::net::W5500{spi, pins::ETH_CS}) != vr::Err::Ok) vr::log::fatal("WEB no network (W5500?)");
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
