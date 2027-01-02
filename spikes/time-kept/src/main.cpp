// What stops SysTick must not stop millis(): light sleeps, and flash pages erased with interrupts off. The LED pin rises when millis() says 5000;
// the scenario compares that with the simulator's clock. With -DKERNEL another task waits for 5000 ms meanwhile and raises a second pin.
#include <verino.h>
#include <verino_settings.h>
#include <verino_sleep.h>
#if defined(KERNEL)
#include <verino_rtos.h>
#endif

#if defined(VR_BACKEND_SAMD21)
vr::Pin done{21, vr::Output}, other{20, vr::Output};   // PA21, PA20
#else
vr::Pin done{31, vr::Output}, other{27, vr::Output};   // PB15, PB11
#endif
#if defined(KERNEL)
static vr::Task<1024> waiter{"waiter", 2, [] {
  vr::delay_ms(5000);
  other.high();
  for (;;) vr::delay_ms(1000);
}};
#endif

VR_APP() {
  using namespace vr::detail::stm32_settings;
#if defined(KERNEL)
  waiter.start();
#endif
  const uint32_t t0 = vr::millis();
  bool ok = true;
  for (int i = 0; i < 6; ++i) ok = ok && Store::erase(sector_at_end(unsigned(i & 1)));   // 96 pages of 20 ms
  const uint32_t t1 = vr::millis();
  for (int i = 0; i < 7; ++i) ok = ok && vr::sleep::light(333) == vr::Err::Ok;
  const uint32_t t2 = vr::millis();
  vr::log::info("KEPT %s, erased in %u ms, slept %u ms", ok ? "ok" : "FAIL", unsigned(t1 - t0), unsigned(t2 - t1));
  while (vr::millis() < 5000) {   // to the millisecond, but mostly asleep
    if (vr::millis() < 4990) vr::delay_ms(5);
  }
  done.high();
  for (;;) vr::delay_ms(1000);
}
