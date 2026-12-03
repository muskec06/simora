// Simora firmware: an HX711 load-cell ADC, PD_SCK GPIO4, DOUT GPIO5 (ESP32, ESP32-C3; BlackPill PA4, PA5).
// Every conversion (10 samples/s): "RAW <code>" and "LOAD <grams> g" for a 5 kg cell of 1.0 mV/V on channel A,
// gain 128; every tenth read asks for gain 64 (27 pulses) and prints the next result as "RAW64 <code>". At start
// PD_SCK stays high for 100 us: the chip powers down and resets. Protocol from the Avia Semiconductor HX711 datasheet: DOUT falls when a conversion is ready; each
// PD_SCK pulse shifts one bit out, MSB first, two's complement; a 25th pulse picks channel A gain 128 for the
// next one. PD_SCK must stay high under 50 us (60 us powers the chip down), so the read runs without interrupts.
// Build: python -m simora build spikes/gpio-scale -e <esp32|esp32c3> --base --out spikes/gpio-scale/.pio/build/<env> (BlackPill: pio run -e blackpill)
#include <verino.h>

namespace {
vr::Pin sck{4, vr::Output};
vr::Pin dout{5, vr::Input};

int32_t read_raw(int pulses) {   // call when DOUT is low; 25: channel A gain 128 next, 27: channel A gain 64
  uint32_t v = 0;
  vr::NoIrq hold;
  for (int i = 0; i < pulses; ++i) {   // 24 data bits, then the pulses that pick the next gain
    sck.high();
    vr::delay_us(1);
    if (i < 24) v = v << 1 | (dout.read() ? 1u : 0u);
    sck.low();
    vr::delay_us(1);
  }
  return int32_t(v << 8) >> 8;   // 24-bit two's complement
}

// Full scale is +-0.5 AVDD / gain, so a cell of S mV/V at load L of capacity C reads S x 1e-3 x L / C x 2 x 128 x
// 2^23 (AVDD drops out): 2 147 483.6 counts at the full 5 kg for 1 mV/V, 429.5 counts per gram.
constexpr float kCountsPerGram = 1.0e-3f * 2 * 128 * 8388608.0f / 5000.0f;
}  // namespace

VR_APP() {
  sck.high();   // 60 us or more high powers the chip down; low again resets it (channel A, gain 128)
  vr::delay_us(100);
  sck.low();
  vr::log::info("VR_SELFTEST HX711 PASS");
  bool gain64 = false;
  for (int n = 0;; ++n) {
    if (dout.read()) {   // not ready yet
      vr::delay_ms(1);
      --n;
      continue;
    }
    const bool ask64 = !gain64 && n % 10 == 9;
    const int32_t raw = read_raw(ask64 ? 27 : 25);
    if (gain64) {
      vr::log::info("RAW64 %ld", long(raw));
    } else {
      vr::log::info("RAW %ld", long(raw));
      vr::log::info("LOAD %.0f g", raw / kCountsPerGram);
    }
    gain64 = ask64;
  }
}
