// Simora firmware: the parity kit (parity/README.md). It prints the same lines on a board and in Simora, so the
// two logs can be laid side by side. Parts that are not fitted are reported absent and left out.
//   PAR begin                                            a run starts; it ends with "PAR done" and starts again
//   PAR clock ticks=<n> ms=<n>                           a 1 kHz timer interrupt against vr::millis(), 1 s, parts idle
//   PAR scan 68 76                                       which of the addresses in kLook acknowledge (7-bit, hex)
//   PAR part <name> <ok|absent>
//   PAR <name> r=<round> <quantity>=<value> ...          ten rounds, 2 s apart (the DHT22's sampling period)
//   PAR <name> r=<round> none                            the part gave no reading
// busy_us: the start of the last status read that still said "converting", counted from the end of the start
// command: the conversion took longer than that. done_us: the first status read that said "finished" had ended.
#include <verino.h>
#include <bme280.h>
#include <dht.h>
#include <ds18b20.h>
#include <hcsr04.h>
#include <mpu6050.h>

namespace {
// The pins of parity/<board>/kit.yaml (tests/test_parity.py compares them).
#if defined(CONFIG_IDF_TARGET_ESP32C3)
constexpr vr::I2cBus kI2c{0, 4, 5};   // SDA, SCL
constexpr vr::PinId kDht = 10, kProbe = 3, kTrig = 0, kEcho = 1;
#elif defined(ESP_PLATFORM)
constexpr vr::I2cBus kI2c{0, 21, 22};
constexpr vr::PinId kDht = 16, kProbe = 17, kTrig = 18, kEcho = 19;
#else
constexpr vr::I2cBus kI2c{1, 1 * 16 + 7, 1 * 16 + 6};   // PB7, PB6
constexpr vr::PinId kDht = 1 * 16 + 0, kProbe = 4, kTrig = 1 * 16 + 12, kEcho = 1 * 16 + 14;   // PB0, PA4, PB12, PB14
#endif
constexpr unsigned kRounds = 10;
// The parts' addresses with the strap either way, and chips that share their modules (AHT20, HMC5883L). Not the whole
// range: Verino keeps at most eight addresses per bus on the ESP32, and a full scan would leave none for the drivers.
constexpr uint8_t kLook[] = {0x1E, 0x38, 0x68, 0x69, 0x76, 0x77};

vr::I2c i2c{kI2c};
Bme280 baro{i2c, 0x76};
Mpu6050 imu{i2c, 0x68};
Dht room{kDht, Dht::Type::dht22};
Ds18b20 probe{kProbe};
Hcsr04 sonar{kTrig, kEcho};

volatile uint32_t ticks = 0;
vr::Timer counter{vr::khz(1), [] { ticks = ticks + 1; }};

struct Busy { bool done; unsigned busy_us, done_us; };

// Polls a started conversion until ready() or the limit, sleeping pause_ms between two reads.
template <class Part> Busy wait(Part& part, uint32_t limit_us, uint32_t pause_ms) {
  const uint32_t t0 = vr::micros();
  uint32_t busy = 0;
  for (;;) {
    const uint32_t before = vr::micros() - t0;
    const bool ready = part.ready();
    const uint32_t after = vr::micros() - t0;
    if (ready) return {true, unsigned(busy), unsigned(after)};
    busy = before;
    if (after > limit_us) return {false, unsigned(busy), unsigned(after)};
    if (pause_ms) vr::delay_ms(pause_ms);
  }
}

bool begin(const char* name, bool ok) {
  vr::log::info("PAR part %s %s", name, ok ? "ok" : "absent");
  return ok;
}

void clock_check() {
  counter.start();
  const uint32_t m0 = vr::millis(), n0 = ticks;
  while (vr::millis() - m0 < 1000) vr::delay_ms(1);
  const uint32_t n = ticks - n0, m = vr::millis() - m0;
  counter.stop();   // the parts' bit timing is measured without it
  vr::log::info("PAR clock ticks=%u ms=%u", unsigned(n), unsigned(m));
}

void scan() {
  char line[3 * sizeof kLook + 1];
  unsigned at = 0;
  line[0] = 0;
  for (const uint8_t a : kLook) {
    uint8_t v;
    if (i2c.read(a, &v, 1) != vr::Err::Ok) continue;
    const char* hex = "0123456789abcdef";
    line[at++] = ' ';
    line[at++] = hex[a >> 4];
    line[at++] = hex[a & 15];
    line[at] = 0;
  }
  vr::log::info("PAR scan%s", line);
}
}  // namespace

VR_APP() {
  for (;;) {
    vr::log::info("PAR begin");
    clock_check();
    scan();
    const bool has_baro = baro.begin();
    const char* baro_name = baro.has_humidity() ? "bme280" : "bmp280";
    if (has_baro) begin(baro_name, true);
    else begin("bmp280", false);
    const bool has_imu = begin("mpu6050", imu.begin());
    const bool has_room = begin("dht22", room.begin());
    const bool has_probe = begin("ds18b20", probe.begin());
    const bool has_sonar = begin("hcsr04", sonar.begin());
    vr::Every round{2000};
    for (unsigned r = 1; r <= kRounds;) {
      if (!round) {
        vr::delay_ms(1);
        continue;
      }
      if (has_baro) {
        const Busy b = baro.trigger() ? wait(baro, 100000, 0) : Busy{};
        const auto m = b.done ? baro.read() : std::nullopt;
        if (!m) vr::log::info("PAR %s r=%u none", baro_name, r);
        else if (baro.has_humidity())
          vr::log::info("PAR bme280 r=%u temperature_c=%.2f pressure_hpa=%.2f humidity_pct=%.1f busy_us=%u done_us=%u", r,
                        m->temperature_c, m->pressure_pa / 100, m->humidity_pct, b.busy_us, b.done_us);
        else
          vr::log::info("PAR bmp280 r=%u temperature_c=%.2f pressure_hpa=%.2f busy_us=%u done_us=%u", r, m->temperature_c,
                        m->pressure_pa / 100, b.busy_us, b.done_us);
      }
      if (has_imu) {
        if (const auto m = imu.read())
          vr::log::info("PAR mpu6050 r=%u ax_mg=%.0f ay_mg=%.0f az_mg=%.0f gx_dps=%.2f gy_dps=%.2f gz_dps=%.2f", r, m->ax_mg,
                        m->ay_mg, m->az_mg, m->gx_mdps / 1000, m->gy_mdps / 1000, m->gz_mdps / 1000);
        else vr::log::info("PAR mpu6050 r=%u none", r);
      }
      if (has_room) {
        if (const auto m = room.read()) vr::log::info("PAR dht22 r=%u temperature_c=%.1f humidity_pct=%.1f", r, m->temperature_c, m->humidity_pct);
        else vr::log::info("PAR dht22 r=%u none", r);
      }
      if (has_probe) {
        const Busy b = probe.trigger() ? wait(probe, 1500000, 1) : Busy{};
        const auto m = b.done ? probe.fetch() : std::nullopt;
        if (m) vr::log::info("PAR ds18b20 r=%u temperature_c=%.2f busy_us=%u done_us=%u", r, m->temperature_c, b.busy_us, b.done_us);
        else vr::log::info("PAR ds18b20 r=%u none", r);
      }
      if (has_sonar) {
        if (const auto cm = sonar.read_cm()) vr::log::info("PAR hcsr04 r=%u distance_cm=%.1f", r, *cm);
        else vr::log::info("PAR hcsr04 r=%u none", r);
      }
      r++;
    }
    vr::log::info("PAR done");
  }
}
