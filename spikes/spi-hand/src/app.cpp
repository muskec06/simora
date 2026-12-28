// Simora phase 31/05b firmware: SPI without the chip's unit, the clock and the data as plain pins (what "software SPI" libraries do).
// The flash is asked for its JEDEC ID, the MAX31865 gets a value in its configuration register and has to give it back, in each of the
// four clock modes; the MCP3008 reads its channel 0 in mode 0. One line per part and mode, "ok" or "bad".
#include <verino.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3)
constexpr vr::PinId kSck = 6, kMosi = 7, kMiso = 2, kFlashCs = 10, kRtdCs = 3, kAdcCs = 5;
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::PinId kSck = 12, kMosi = 11, kMiso = 13, kFlashCs = 10, kRtdCs = 9, kAdcCs = 8;
#elif defined(ESP_PLATFORM)
constexpr vr::PinId kSck = 18, kMosi = 23, kMiso = 19, kFlashCs = 21, kRtdCs = 5, kAdcCs = 32;   // GPIO32: the second output register
#elif defined(VR_BACKEND_MCUX)
constexpr vr::PinId kSck = 76, kMosi = 78, kMiso = 79, kFlashCs = 4, kRtdCs = 5, kAdcCs = 77;   // GPIO3_IO12, 14, 15; GPIO1_IO04, 05; GPIO3_IO13
#elif defined(VR_BACKEND_NRF52)
constexpr vr::PinId kSck = 1 * 32 + 15, kMosi = 1 * 32 + 13, kMiso = 1 * 32 + 14, kFlashCs = 1 * 32 + 12, kRtdCs = 1 * 32 + 11, kAdcCs = 1 * 32 + 10;
#else
constexpr vr::PinId kSck = 5, kMosi = 7, kMiso = 6, kFlashCs = 4, kRtdCs = 1 * 16 + 0, kAdcCs = 1 * 16 + 1;   // PA5, PA7, PA6; PA4, PB0, PB1
#endif
vr::Pin flash_cs{kFlashCs, vr::Output}, rtd_cs{kRtdCs, vr::Output}, adc_cs{kAdcCs, vr::Output};
vr::Pin sck{kSck, vr::Output}, mosi{kMosi, vr::Output};
vr::Pin miso{kMiso, vr::Input};

// One chip-select cycle: n bytes out and in, most significant bit first. mode: CPOL << 1 | CPHA.
void by_hand(vr::Pin& cs, int mode, uint8_t* b, int n) {
  const bool idle = mode & 2, late = mode & 1;
  sck.write(idle);
  vr::delay_us(1);
  cs.low();
  for (int i = 0; i < n; ++i) {
    uint8_t in = 0;
    for (int k = 7; k >= 0; --k) {
      if (late) sck.write(!idle);     // the leading edge changes the data
      mosi.write((b[i] >> k) & 1);
      vr::delay_us(1);
      in = uint8_t(in << 1 | miso.read());   // as a unit does: what is there at the edge, not what the edge brings
      sck.write(late ? idle : !idle);   // the sampling edge
      vr::delay_us(1);
      if (!late) sck.write(idle);
    }
    b[i] = in;
  }
  cs.high();
}

bool flash_ok(int mode) {
  uint8_t b[4] = {0x9F};
  by_hand(flash_cs, mode, b, 4);
  return b[1] == 0xEF && b[2] == 0x40 && b[3] == 0x16;
}

bool rtd_ok(int mode, uint8_t value) {
  uint8_t set[2] = {0x80, value}, get[2] = {0x00, 0};
  by_hand(rtd_cs, mode, set, 2);
  by_hand(rtd_cs, mode, get, 2);
  return get[1] == value;
}

int adc_mv() {
  uint8_t b[3] = {0x01, 0x80, 0};   // start bit, then single-ended channel 0: the answer begins in the byte that names it
  by_hand(adc_cs, 0, b, 3);
  return ((b[1] & 3) << 8 | b[2]) * 3300 / 1024;
}
}  // namespace

VR_APP() {
  flash_cs.high(), rtd_cs.high(), adc_cs.high();
  for (;;) {
    for (int m = 0; m < 4; ++m) {
      vr::log::info("FLASH mode %d %s", m, flash_ok(m) ? "ok" : "bad");
      vr::log::info("RTD mode %d %s", m, rtd_ok(m, m & 1 ? 0x10 : 0x01) ? "ok" : "bad");
    }
    vr::log::info("ADC %d mV", adc_mv());
    vr::delay_ms(500);
  }
}
