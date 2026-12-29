// Simora firmware: Verino's DHT driver, a DHT22 on GPIO4 and a DHT11 on GPIO5 (ESP32, ESP32-C3, ESP32-C6; BlackPill PA4, PA5; RT1064 GPIO1_IO04, IO05).
// Every 2 s: "DHT22 <t> <rh>" and "DHT11 <t> <rh>", or "DHT22 none" when the frame did not come or failed its sum.
// Build: python -m simora build spikes/gpio-dht -e <esp32|esp32c3> --base --out spikes/gpio-dht/.pio/build/<env> (BlackPill: pio run -e blackpill)
#include <verino.h>
#include <dht.h>

namespace {
Dht dht22{4, Dht::Type::dht22};
Dht dht11{5, Dht::Type::dht11};
}  // namespace

VR_APP() {
  if (!vr::begin(dht22, dht11)) vr::log::fatal("DHT missing");
  vr::Every sample{2000};
  for (;;) {
    if (!sample) continue;
    if (auto m = dht22.read()) vr::log::info("DHT22 %.1f %.1f", m->temperature_c, m->humidity_pct);
    else vr::log::info("DHT22 none");
    if (auto m = dht11.read()) vr::log::info("DHT11 %.1f %.1f", m->temperature_c, m->humidity_pct);
    else vr::log::info("DHT11 none");
  }
}
