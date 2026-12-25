// Simora phase 25/04 firmware: 51200 samples a second of one ADC pin through DMA (Verino's AnalogStream: adc_continuous on the ESP32 family).
// It counts its samples for two seconds to learn the rate the chip really makes, then says for every 0.2 s: the mean, the frequency (from the
// rising passes through the mean before) and how high 50 Hz and 150 Hz are.
#include <verino.h>

#include <cmath>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::PinId kPin = 1;
#elif defined(CONFIG_IDF_TARGET_ESP32C3)
constexpr vr::PinId kPin = 0;
#elif defined(CONFIG_IDF_TARGET_ESP32)
constexpr vr::PinId kPin = 34;
#elif defined(VR_BACKEND_MCUX)
constexpr vr::PinId kPin = 0 * 32 + 16;   // GPIO1_IO16
#elif defined(VR_BACKEND_NRF52)
constexpr vr::PinId kPin = 3;             // P0.03, AIN1
#else
constexpr vr::PinId kPin = 0 * 16 + 1;    // PA1
#endif
vr::AnalogStream adc{kPin, 51200};
uint16_t raw[64];
int16_t mv_at[65];    // to_mv() of every 64th code: the ESP32-C3's correction takes too long for every sample (divisions of 64 bits)

int16_t wave[1024];   // one period of a sine

// Whole numbers for every sample: the ESP32-C3 and the F103 have no floating point unit.
struct Tone {
  uint32_t phase = 0, step = 0;
  int64_t a = 0, b = 0;
  void start(float hz, float rate) { phase = 0, step = uint32_t(hz / rate * 4294967296.0f), a = b = 0; }
  void take(int x) {
    const unsigned at = phase >> 22;
    a += x * wave[at], b += x * wave[(at + 256) & 1023];
    phase += step;
  }
  float height(int n) const { return 2.0f / n / 32767 * hypotf(float(a), float(b)); }
};
}  // namespace

VR_APP() {
  for (int i = 0; i < 1024; i++) wave[i] = int16_t(lroundf(32767 * sinf(2 * float(M_PI) * i / 1024)));
  const vr::Err err = adc.begin();
  if (err != vr::Err::Ok) vr::log::error("no stream");
  for (int i = 0; i <= 64; i++) mv_at[i] = int16_t(adc.to_mv(uint16_t(i < 64 ? 64 * i : 4095)));
  vr::delay_ms(20);
  while (adc.read(raw, 64)) {}
  while (adc.available() == 0) {}         // samples come in groups: the count goes from the arrival of one group to that of another
  const uint32_t t0 = vr::micros();
  uint32_t came = t0;
  while (adc.read(raw, 64)) {}
  uint32_t total = 0;
  Tone tone[2];
  float rate = 0, first_pass = 0, last_pass = 0;
  int mean = 0, sum = 0, last = 0;
  int window = 0, n = 0, passes = 0, k = 0;
  for (;;) {
    size_t got;
    while ((got = adc.read(raw, 64)) != 0) {
      total += got;
      came = vr::micros();
      for (size_t i = 0; i < got && window; i++) {
        const int code = raw[i], mv = mv_at[code >> 6] + (mv_at[(code >> 6) + 1] - mv_at[code >> 6]) * (code & 63) / 64;
        sum += mv;
        const int x = mv - mean;
        tone[0].take(x), tone[1].take(x);
        if (n && last < 0 && x >= 0) {
          last_pass = n - float(x) / (x - last);
          if (passes++ == 0) first_pass = last_pass;
        }
        last = x;
        if (++n < window) continue;
        const int mhz = passes > 1 ? int(lroundf(1000 * (passes - 1) * rate / (last_pass - first_pass))) : 0;
        mean = (sum + n / 2) / n;
        if (k++)
          vr::log::info("%d: %d samples/s, mean %d mV, %d mHz, 50 Hz %d mV, 150 Hz %d mV", k - 1, int(lroundf(rate)), mean, mhz,
                        int(lroundf(tone[0].height(n))), int(lroundf(tone[1].height(n))));
        window = 0;
      }
    }
    const uint32_t us = came - t0;
    if (window == 0 && us > 2000000u) {
      rate = total * 1e6f / us;
      window = int(lroundf(rate / 5));
      tone[0].start(50, rate), tone[1].start(150, rate);
      sum = last = 0;
      n = passes = 0;
    }
    vr::delay_ms(1);
  }
}
