// Sleep on STM32F4. After power-on: light sleep (STOP) 500 ms by the RTC timer, then up to 5 s or until the
// KEY button (PA0, low when pressed), then deep sleep (STANDBY) for 800 ms. After that timer wake-up: STANDBY
// until PA0 rises (WKUP pin: the button released). After that pin wake-up: done. Logs why each sleep ended
// and how long a light sleep took by millis(); the LED (PC13) is on while awake.
#include <verino.h>
#include <verino_sleep.h>

namespace {
constexpr vr::PinId kKey = 0, kLed = 2 * 16 + 13;   // PA0, PC13
vr::Pin key{kKey, vr::InputPullup};
vr::Pin led{kLed, vr::Output};
const char* name(vr::sleep::Wake w) {
  return w == vr::sleep::Wake::Timer ? "timer" : w == vr::sleep::Wake::Pin ? "button" : "power-on";
}
uint32_t over_drive() {   // F446 and F767: ODEN and ODSWEN, which STOP switches off
#if defined(PWR_CR1_ODEN) && defined(PWR_CSR1_ODRDY)
  return PWR->CR1 & (PWR_CR1_ODEN | PWR_CR1_ODSWEN);
#elif defined(PWR_CR_ODEN)
  return PWR->CR & (PWR_CR_ODEN | PWR_CR_ODSWEN);
#else
  return 0;
#endif
}
}  // namespace

VR_APP() {
  const uint32_t od = over_drive();
  const vr::sleep::Wake why = vr::sleep::reason();
  vr::log::info("SLEEP start after %s", name(why));
  if (why == vr::sleep::Wake::Timer) {
    vr::log::info("SLEEP deep until PA0 rises");
    vr::sleep::deep(vr::sleep::kNoTimer, kKey, true);
    vr::log::fatal("SLEEP deep sleep refused");
  }
  if (why == vr::sleep::Wake::Pin) {
    vr::log::info("SLEEP standby done");
    for (;;) vr::delay_ms(1000);
  }
  for (unsigned n = 0; n < 3; ++n) {
    uint32_t t0 = vr::millis();
    led.write(false);
    vr::sleep::light(n == 0 ? 500 : 5000, kKey, false);
    led.write(true);
    vr::log::info("SLEEP %u ended by %s after %u ms", n, name(vr::sleep::reason()), unsigned(vr::millis() - t0));
    while (!key.read()) vr::delay_ms(10);
  }
  if (over_drive() != od) {
    vr::log::error("SLEEP over-drive lost");
    for (;;) vr::delay_ms(1000);
  }
  vr::log::info("SLEEP done; deep for 800 ms");
  vr::sleep::deep(800);
  vr::log::fatal("SLEEP deep sleep refused");
}
