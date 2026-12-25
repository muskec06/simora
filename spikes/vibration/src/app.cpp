// Simora phase 25/03 firmware: an IIS3DWB at 26.667 kHz, read from its FIFO every 5 ms. Each second (26667 samples) it says how high the tone
// of TONE_HZ is on X (Goertzel), the mean of Y and Z, and how many samples are missing (the tags' slots, the FIFO's overrun flag).
// READ_MS: a longer pause between two reads; the FIFO holds 512 samples, 19.2 ms.
#include <verino.h>

#include <cmath>

#ifndef TONE_HZ
#define TONE_HZ 500
#endif
#ifndef READ_MS
#define READ_MS 5
#endif

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::SpiBus kSpi{2, 12, 11, 13};   // FSPI: SCK GPIO12, MOSI GPIO11, MISO GPIO13
constexpr vr::PinId kCs = 10;
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // SPI1: SCK PA5, MOSI PA7, MISO PA6
constexpr vr::PinId kCs = 0 * 16 + 4;
#endif
constexpr int kRate = 26667;
constexpr size_t kWords = 128;   // in one transfer
vr::Spi spi{kSpi};
vr::SpiDevice imu{spi, kCs, vr::mhz(10)};
uint8_t fifo[kWords * 7];

uint8_t reg(uint8_t addr) {
  const uint8_t w = addr | 0x80;
  uint8_t r = 0;
  imu.write_read(&w, 1, &r, 1);
  return r;
}
void set(uint8_t addr, uint8_t value) {
  const uint8_t w[2] = {addr, value};
  imu.write(w, 2);
}
int16_t s16(const uint8_t* p) { return int16_t(p[0] | p[1] << 8); }
}  // namespace

VR_APP() {
  vr::log::info("WHO %02x", reg(0x0F));
  set(0x12, 0x01);                        // software reset
  while (reg(0x12) & 0x01) vr::delay_ms(1);
  set(0x12, 0x44);                        // BDU, address increments
  set(0x09, 0x0A);                        // every sample into the FIFO
  set(0x10, 0xA0 | 0x08);                 // on, 4 g
  vr::delay_ms(12);                       // valid after 10 ms
  set(0x0A, 0x06);                        // continuous
  const float coeff = 2 * cosf(2 * float(M_PI) * TONE_HZ / kRate);
  float s1 = 0, s2 = 0;
  int64_t y = 0, z = 0;
  int n = 0, second = 0, missing = 0, overruns = 0, slot = -1;
  for (;;) {
    const uint8_t w = 0x3A | 0x80;
    uint8_t st[2];
    imu.write_read(&w, 1, st, 2);
    if (st[1] & 0x08) overruns++;
    size_t words = st[0] | (st[1] & 3) << 8;
    if (words == 0) vr::log::error("FIFO empty");
    while (words) {
      const size_t now = words < kWords ? words : kWords;
      const uint8_t from = 0x78 | 0x80;
      imu.write_read(&from, 1, fifo, now * 7);
      words -= now;
      for (size_t i = 0; i < now; i++) {
        const uint8_t* p = fifo + 7 * i;
        if (p[0] >> 3 != 2 || __builtin_parity(p[0])) vr::log::error("TAG %02x", p[0]);
        const int here = p[0] >> 1 & 3;
        if (slot >= 0) missing += (here - slot - 1) & 3;
        slot = here;
        const float s0 = float(s16(p + 1)) + coeff * s1 - s2;
        s2 = s1;
        s1 = s0;
        y += s16(p + 3);
        z += s16(p + 5);
        if (++n < kRate) continue;
        const float height = 2.0f / kRate * sqrtf(s1 * s1 + s2 * s2 - coeff * s1 * s2);   // digits; 0.122 mg each at 4 g
        vr::log::info("second %d at %d ms: tone %d mg, y %d, z %d mg, missing %d, overruns %d", ++second, int(vr::millis()),
                      int(lroundf(height * 0.122f)), int(lroundf(float(y) / kRate * 0.122f)), int(lroundf(float(z) / kRate * 0.122f)), missing, overruns);
        s1 = s2 = 0;
        y = z = 0;
        n = 0;
      }
    }
    vr::delay_ms(READ_MS);
  }
}
