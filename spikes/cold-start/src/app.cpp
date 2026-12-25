// Simora firmware that counts its starts in RAM without a start value, which keeps its content over a restart of the chip alone. "BOOT <n>, up <ms>".
// The good app knows by a second word whether the count means anything. With the mode pin high it trusts the count, and on
// a simulator with zeros in RAM that looks right.
#include <verino.h>
#if defined(ESP_PLATFORM)
#include <esp_attr.h>
#include <esp_system.h>
#endif

namespace {
#if defined(VR_BACKEND_MCUX)
vr::Pin mode{0 * 32 + 5, vr::InputPulldown};   // GPIO1_IO05
#else
vr::Pin mode{4, vr::InputPulldown};            // PA4, P0.04, GPIO4
#endif
// Not VR_KEEP: Verino clears that after power-up.
struct Kept { uint32_t count, check; };
#if defined(ESP_PLATFORM)
__NOINIT_ATTR Kept kept;
#else
__attribute__((section(".nobody_sets,\"aw\",%nobits@"))) Kept kept;   // @: the rest of the compiler's own section flags is a comment
#endif
}  // namespace

VR_APP() {
  vr::delay_ms(20);   // the pin has its level
  const bool naive = mode.read();
  if (!naive && kept.check != ~kept.count) kept.count = 0;
  ++kept.count;
  kept.check = ~kept.count;
  vr::log::info("BOOT %u, up %u ms", unsigned(kept.count), unsigned(vr::millis()));   // the clock starts again with the chip
  vr::delay_ms(500);
  if (kept.count < 3) {   // a restart of the chip alone: SYSRESETREQ in SCB->AIRCR, the same on every Cortex-M
#if defined(ESP_PLATFORM)
    esp_restart();
#else
    *reinterpret_cast<volatile uint32_t*>(0xE000ED0C) = 0x05FA0004;
#endif
    for (;;) {}
  }
  vr::log::info("RUN");
  for (;;) vr::delay_ms(1000);
}
