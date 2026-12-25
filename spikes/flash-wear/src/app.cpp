// Simora phase 24/01 firmware: a record of 1000 bytes saved every SAVE_MS, as a device that keeps its counters "so that nothing is lost".
#include <verino.h>
#include <verino_settings.h>

#ifndef SAVE_MS
#define SAVE_MS 20
#endif

struct Record {
  uint32_t count;
  uint8_t rest[996];
};

vr::Settings cfg{"wear"};

VR_APP() {
  static Record r{};
  vr::Every save{SAVE_MS};
  vr::log::info("WEAR start");
  for (;;) {
    if (save) {
      ++r.count;
      if (cfg.set("rec", r) != vr::Err::Ok) vr::log::error("WEAR save failed");
      else if (r.count % 100 == 0) vr::log::info("WEAR saved %u", unsigned(r.count));
    }
    vr::delay_ms(1);
  }
}
