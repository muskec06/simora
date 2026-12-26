// A 1 kHz timer that reloads in hardware keeps its rate when its interrupt runs late (TRM: the counter reloads at the alarm):
// "load": two seconds beside SPI reads without a pause; 1000 a second. With -DOFF_MS=20 interrupts are off for 20 ms in each second, and
// about 19 of the 20 ticks are lost: the timer's one pending interrupt is all that is left of them.
// "after": interrupts were off for 2.5 ms, so the alarm's value has passed when the interrupt enables it again; it must go on (ESP32 TRM
// 10.2.3: the alarm is triggered immediately).
#include <freertos/FreeRTOS.h>
#include <sdkconfig.h>
#include <verino.h>
#ifndef OFF_MS
#define OFF_MS 0
#endif

#if CONFIG_IDF_TARGET_ESP32
vr::Spi spi{vr::SpiBus{2, 14, 13, 12}};
vr::SpiDevice dev{spi, 15, vr::mhz(4)};
#else
vr::Spi spi{vr::SpiBus{2, 6, 7, 5}};
vr::SpiDevice dev{spi, 4, vr::mhz(4)};
#endif
volatile uint32_t ticks = 0;
vr::Timer tick{1000, [] { ticks = ticks + 1; }};

static void off_us(uint32_t us) {
  static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
  portENTER_CRITICAL(&mux);
  vr::delay_us(us);
  portEXIT_CRITICAL(&mux);
}

template <class F> static void rate(const char* what, uint32_t ms, F work) {
  const uint32_t t0 = vr::micros(), n0 = ticks;
  while (vr::micros() - t0 < ms * 1000) work();
  const uint32_t n = ticks - n0, us = vr::micros() - t0;
  vr::log::info("%s %u a second", what, unsigned((uint64_t(n) * 1000000 + us / 2) / us));
}

VR_APP() {
  vr::delay_ms(100);
  uint32_t last = vr::millis();
  rate("load", 2000, [&] {
    uint8_t c = 0x9F, r[32];
    dev.write_read(&c, 1, r, sizeof r);
    if (OFF_MS && vr::millis() - last >= 1000 - OFF_MS) { last = vr::millis(); off_us(OFF_MS * 1000); }
  });
  off_us(2500);
  rate("after", 1000, [] { vr::delay_ms(10); });
}
