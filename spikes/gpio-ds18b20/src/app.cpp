// Simora firmware: Verino's DS18B20 driver on GPIO4 (BlackPill PA4; 1-Wire, open drain, 4.7 k pull-up).
// At start "ROM <8 bytes hex>"; once a second "DS18B20 <t C, 2 decimals>" or "DS18B20 none".
// Build: python -m simora build spikes/gpio-ds18b20 -e <esp32|esp32c3> --base --out spikes/gpio-ds18b20/.pio/build/<env> (BlackPill: pio run -e blackpill)
#include <verino.h>
#include <ds18b20.h>

namespace {
Ds18b20 probe{4};
}  // namespace

VR_APP() {
  if (!vr::begin(probe)) vr::log::fatal("DS18B20 missing");
  const uint8_t* r = probe.rom();
  vr::log::info("ROM %02x%02x%02x%02x%02x%02x%02x%02x", r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]);
  vr::Every sample{1000};
  for (;;) {
    if (!sample) continue;
    if (auto m = probe.read()) vr::log::info("DS18B20 %.2f", m->temperature_c);
    else vr::log::info("DS18B20 none");
  }
}
