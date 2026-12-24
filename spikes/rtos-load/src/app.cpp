// FreeRTOS under load (verino_rtos.h): a 1 kHz interrupt fills a queue, two tasks share one SPI bus and compute in floating point, the app
// task empties the queue. 3000 items at 1 kHz take 3000 ms. In the 100 ms that the app then sleeps 100 more ticks come and the queue takes 16
// of them: 84 are lost. Then STOP for 700 ms: HAL's tick and the kernel's go on together (+ 5 + 1 ms of delay_ms).
// With -DOVERFLOW a task of 1 KB calls itself 12 times: the kernel must name it.
#include <verino.h>
#include <verino_rtos.h>
#if defined(VR_BACKEND_NRF52)
#include <verino_sleep.h>
vr::Spi spi{{3, 32 + 15, 32 + 13, 32 + 14}};
constexpr vr::PinId kCs = 32 + 12;
#elif defined(VR_BACKEND_MCUX)   // no vr::sleep there (T-029)
vr::Spi spi{{1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15}};
constexpr vr::PinId kCs = 4;
#else
#include <verino_sleep.h>
vr::Spi spi{{1, 5, 7, 6}};
constexpr vr::PinId kCs = 4;
#endif
vr::SpiDevice flash{spi, kCs, vr::mhz(4)};
vr::Queue<uint32_t, 16> q;
volatile uint32_t bad = 0, a = 0, b = 0, ticks = 0, lost = 0;
vr::Timer tick{1000, [] { ticks = ticks + 1; if (q.send(uint32_t(ticks)) != vr::Err::Ok) lost = lost + 1; }};
static void id(volatile uint32_t& n) { uint8_t c = 0x9F, r[3] = {}; auto e = flash.write_read(&c, 1, r, 3); if (e != vr::Err::Ok || r[0] != 0xEF || r[1] != 0x40) bad = bad + 1; n = n + 1; }
volatile float fa = 1, fb = 1;
static vr::Task<2048> t1{"one", 4, [] { for (;;) { id(a); fa = fa * 1.0001f + 0.5f; vr::delay_ms(1); } }};
static vr::Task<2048> t2{"two", 4, [] { for (;;) { id(b); fb = fb * 1.0002f + 0.25f; vr::delay_ms(1); } }};
#ifdef OVERFLOW
static uint32_t deep(uint32_t n) { volatile uint32_t x[16]; x[0] = n; if (n) x[1] = deep(n - 1); vr::delay_ms(1); return x[1] + x[0]; }
static vr::Task<1024> t3{"small", 3, [] { deep(12); }};
#endif
VR_APP() {
  t1.start(); t2.start();
#ifdef OVERFLOW
  t3.start();
#endif
  uint32_t t0 = vr::millis(), n = 0;
  for (int k = 0; k < 3000; ++k) if (q.receive(100)) ++n;
  uint32_t dt = vr::millis() - t0;
  uint32_t u0 = vr::micros(); vr::delay_ms(100); uint32_t du = vr::micros() - u0;
  vr::log::info("T n %u ticks %u lost %u ms %u bad %u a %d b %d us %u", unsigned(n), unsigned(ticks), unsigned(lost), unsigned(dt), unsigned(bad), a > 1000, b > 1000, unsigned(du));
#if !defined(VR_BACKEND_MCUX)
  tick.stop(); uint32_t s0 = vr::millis(), k0 = xTaskGetTickCount(); auto e = vr::sleep::light(700); vr::delay_ms(5);
  vr::log::info("S %c ms %u kernel %u", e == vr::Err::Ok ? 'k' : 'x', unsigned(vr::millis() - s0), unsigned(xTaskGetTickCount() - k0));
#endif
}
