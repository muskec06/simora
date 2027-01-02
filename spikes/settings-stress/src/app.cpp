// vr::Settings stress on the flash stores of F1, F7, G0 and L4 (Verino C-39): enough writes to fill an 8 KB area many
// times (each fill compacts into the other area), a 1 KB value, a removed key and a removed namespace.
#include <verino.h>
#include <verino_settings.h>

#include <cstring>

struct Blob { uint8_t d[1024]; };

VR_APP() {
  {   // the flash controller: a program leaves its mark, an erase of the area clears all of it
    using namespace vr::detail::stm32_settings;
    Sector z = sector_at_end(0);
    uint8_t zeros[kHead] = {};   // one unit: 8 bytes, 32 on the SAM D21
    bool ok = Store::program_unit(z.base, zeros) && Store::program_unit(z.base + z.size - kHead, zeros) &&
              word_at(z.base) == 0 && word_at(z.base + z.size - kHead) == 0;
    bool erased = Store::erase(z) && word_at(z.base) == 0xFFFFFFFFu && word_at(z.base + z.size - kHead) == 0xFFFFFFFFu &&
                  word_at(z.base + z.size / 2) == 0xFFFFFFFFu;
    vr::log::info("ERASE %s", ok && erased ? "ok" : "FAIL");
    if (!(ok && erased)) vr::log::info("ERASE detail prog %d erased %d first 0x%08x last 0x%08x", ok, erased, unsigned(word_at(z.base)), unsigned(word_at(z.base + z.size - kHead)));
  }
  vr::Settings a{"a"}, b{"b"};
  static Blob blob;
  for (unsigned k = 0; k < sizeof blob.d; ++k) blob.d[k] = uint8_t(k * 7);
  vr::Err se = b.erase_all();
  if (se == vr::Err::Ok) se = a.set("gone", 1u);
  if (se == vr::Err::Ok) se = a.erase("gone");
  if (se == vr::Err::Ok) se = b.set("x", 5u);
  if (se == vr::Err::Ok) se = a.set("blob", blob);
#if defined(VR_STM32_SERIES_F7)   // areas of 256 KB: the 1 KB value fills them twice
  for (unsigned k = 0; k < 600 && se == vr::Err::Ok; ++k) se = a.set("blob", blob);
#endif
  unsigned writes = 0;
  for (; writes < 3000 && se == vr::Err::Ok; ++writes) se = a.set(writes % 2 ? "odd" : "even", writes);
  if (se == vr::Err::Ok) se = b.erase_all();
  auto got = a.get<Blob>("blob");
  bool blob_ok = got && memcmp(got->d, blob.d, sizeof blob.d) == 0;
  bool ok = se == vr::Err::Ok && a.get<unsigned>("odd").value_or(0) == 2999 &&
            a.get<unsigned>("even").value_or(0) == 2998 && !a.has("gone") && !b.has("x") && blob_ok;
  vr::log::info("STRESS %s err %u writes %u", ok ? "ok" : "FAIL", unsigned(se), writes);
  for (;;) vr::delay_ms(1000);
}
