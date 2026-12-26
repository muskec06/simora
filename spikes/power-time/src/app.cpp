// A known rhythm: four times 0.25 s of work, 0.25 s of waiting, 0.5 s of light sleep, then 2 s of deep sleep, then waiting only.
// FORGOT is the app of somebody who forgot: it waits where it could sleep.
#include <verino.h>
#include <verino_sleep.h>

namespace {
void work(uint32_t ms) {
  const uint32_t t0 = vr::micros();
  while (vr::micros() - t0 < ms * 1000u) {
    for (int i = 0; i < 500; ++i) __asm__ volatile("nop");   // reading a timer is slow in a simulator
  }
}
void rest(uint32_t ms) {
#ifdef FORGOT
  vr::delay_ms(ms);
#else
  vr::sleep::light(ms);
#endif
}
}  // namespace

VR_APP() {
  if (vr::sleep::reason() == vr::sleep::Wake::Timer) {
    vr::log::info("POWER back");
    for (;;) vr::delay_ms(1000);
  }
  for (int i = 0; i < 4; ++i) {
    work(250);
    vr::delay_ms(250);
    rest(500);
  }
  vr::log::info("POWER rhythm done");
  vr::delay_ms(20);   // the line leaves the UART
#ifdef FORGOT
  vr::delay_ms(2000);
  vr::log::info("POWER back");
  for (;;) vr::delay_ms(1000);
#else
  vr::sleep::deep(2000);
#endif
}
