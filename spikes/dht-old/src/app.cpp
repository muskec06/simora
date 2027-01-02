// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora phase 50/01: a DHT22 on GPIO4 (PA4), read at the start and then every 12 s. The sensor measures after each answer, so an answer carries what
// was measured at the read before it (AM2302 data sheet). This firmware reads twice, 2 s apart, and takes the second; with GPIO5 (PA5) low it reads once.
#include <verino.h>
#include <dht.h>

namespace {
Dht room{4, Dht::Type::dht22};
vr::Pin once{5, vr::InputPullup};
}  // namespace

VR_APP() {
  if (!vr::begin(room)) vr::log::fatal("DHT missing");
  for (;;) {
    vr::delay_ms(2000);
    auto m = room.read();
    if (once.read()) {
      vr::delay_ms(2000);
      m = room.read();
    }
    if (m) vr::log::info("T %.1f", m->temperature_c);
    else vr::log::info("T none");
    vr::delay_ms(10000);
  }
}
