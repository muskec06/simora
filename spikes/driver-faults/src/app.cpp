// Simora firmware: every I2C and SPI driver of Verino that can be asked something, on one bus each. Each edge on STEP starts the next round:
//   1 plugged     begin() and one read at once: the value that the scenario set
//   2 unplugged   one read, then begin(): both must say that nothing answers
//   3 back        only read(), as an application's loop does it: every value must be right, and one must come within 7 s
//   4 noisy       ten reads: how many wrong values the driver hands out
// "F<round> <driver> <ok|err> <value>", in round 3 also the milliseconds, and at the end of a round "F<round> done bad <n>".
#include <verino.h>
#include <ads1115.h>
#include <ads1220.h>
#include <aht20.h>
#include <bh1750.h>
#include <bme280.h>
#include <drv8830.h>
#include <ds3231.h>
#include <eeprom24.h>
#include <ina219.h>
#include <ina226.h>
#include <lcd1602.h>
#include <lis2dw12.h>
#include <lis3dh.h>
#include <lsm6dso.h>
#include <max17048.h>
#include <max31855.h>
#include <max31865.h>
#include <max6675.h>
#include <mcp23008.h>
#include <mcp23017.h>
#include <mcp23s17.h>
#include <mcp3008.h>
#include <mcp4725.h>
#include <mfrc522.h>
#include <mpu6050.h>
#include <pca9555.h>
#include <pca9685.h>
#include <pcf8574.h>
#include <scd4x.h>
#include <sht3x.h>
#include <sht4x.h>
#include <ssd1306.h>
#include <tca9548a.h>
#include <w25q.h>
#include <xpt2046.h>

namespace {
struct Pins { vr::I2cBus i2c; vr::SpiBus spi; vr::PinId step, cs[9]; };
#if defined(CONFIG_IDF_TARGET_ESP32C3)
constexpr Pins kPins{{0, 5, 6}, {2, 4, 7, 2}, 3, {0, 1, 8, 9, 10, 18, 19, 20, 12}};
#elif defined(CONFIG_IDF_TARGET_ESP32C5)
constexpr Pins kPins{{0, 8, 9}, {2, 6, 7, 2}, 3, {10, 0, 1, 4, 5, 23, 24, 25, 26}};
#elif defined(CONFIG_IDF_TARGET_ESP32C6)
constexpr Pins kPins{{0, 22, 23}, {2, 6, 7, 2}, 3, {10, 11, 18, 19, 20, 21, 0, 1, 4}};
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr Pins kPins{{0, 8, 9}, {2, 12, 11, 13}, 4, {10, 14, 15, 16, 17, 18, 5, 6, 7}};
#elif defined(ESP_PLATFORM)
constexpr Pins kPins{{0, 21, 22}, {3, 18, 23, 19}, 4, {5, 25, 26, 27, 32, 33, 13, 14, 16}};
#elif defined(VR_BACKEND_NUMICRO)   // I2C0 PC0, PC1; SPI0 PA2, PA0, PA1; PB2; PA3 to PA7, PB3 to PB6
constexpr Pins kPins{{0, 32, 33}, {0, 2, 0, 1}, 18, {3, 4, 5, 6, 7, 19, 20, 21, 22}};
#elif defined(VR_BACKEND_SAMD21)   // SERCOM3 PA22, PA23; SERCOM4 PB11, PB10, PA12; PA15; PA18 to PA20, PA14 to PA19
constexpr Pins kPins{{3, 22, 23}, {4, 43, 42, 12}, 15, {18, 7, 6, 21, 20, 14, 9, 16, 19}};
#else   // BlackPill: PB7, PB6; PA5, PA7, PA6; PA0; PA4, PB0, PB1, PB10, PB12, PB13, PB14, PB15, PA8
constexpr Pins kPins{{1, 16 + 7, 16 + 6}, {1, 5, 7, 6}, 0, {4, 16 + 0, 16 + 1, 16 + 10, 16 + 12, 16 + 13, 16 + 14, 16 + 15, 8}};
#endif
vr::I2c i2c{kPins.i2c};
vr::Spi spi{kPins.spi};
vr::Pin step{kPins.step, vr::InputPullup};

Ads1115 ads1115{i2c, 0x48, Ads1115::Range::mv4096};
Aht20 aht20{i2c};
Bh1750 bh1750{i2c};
Bme280 bme280{i2c};
Drv8830 drv8830{i2c, 0x61};
Ds3231 ds3231{i2c};
Eeprom24 eeprom24{i2c};
Ina219 ina219{i2c, 0x40};
Ina226 ina226{i2c, 0x41};
Lcd1602 lcd1602{i2c};
Lis2dw12 lis2dw12{i2c};
Lis3dh lis3dh{i2c};
Lsm6dso lsm6dso{i2c};
Mcp23008 mcp23008{i2c, 0x20};
Mcp23017 mcp23017{i2c, 0x21};
Mcp4725 mcp4725{i2c, 0x60};
Mpu6050 mpu6050{i2c, 0x69};
Pca9555 pca9555{i2c, 0x22};
Pca9685 pca9685{i2c, 0x43};
Pcf8574 pcf8574{i2c, 0x24};
Scd4x scd4x{i2c};
Sht3x sht3x{i2c, 0x45};
Sht4x sht4x{i2c, 0x44};
Ssd1306 ssd1306{i2c};
Tca9548a tca9548a{i2c};
Max31855 max31855{spi, kPins.cs[0]};
Max6675 max6675{spi, kPins.cs[1]};
Mcp23s17 mcp23s17{spi, kPins.cs[2]};
Mcp3008 mcp3008{spi, kPins.cs[3]};
Mfrc522 mfrc522{spi, kPins.cs[4]};
Xpt2046 xpt2046{spi, kPins.cs[5]};
Max31865 max31865{spi, kPins.cs[6]};
Ads1220 ads1220{spi, kPins.cs[7], Ads1220::Gain::x128};
W25q w25q{spi, kPins.cs[8]};
Max17048 max17048{i2c};

using Value = std::optional<int32_t>;
template <class T, class F>
Value of(const std::optional<T>& m, F f) { return m ? Value(int32_t(f(*m))) : std::nullopt; }
Value done(bool ok) { return ok ? Value(1) : std::nullopt; }   // a part that only takes: it took the write

template <class D>
bool ready(D& d, uint32_t ms) {
  const uint32_t t0 = vr::millis();
  while (!d.ready())
    if (vr::millis() - t0 > ms) return false;
    else vr::delay_ms(2);
  return true;
}

struct Dut {
  const char* name;
  bool (*begin)();
  Value (*read)();
  int32_t slack;    // rounding and noise of the part
  int32_t want;     // from the inputs in the scenario
};
Dut duts[] = {
    {"ads1115", [] { return ads1115.begin(); }, [] { return of(ads1115.read_mv(0), [](float v) { return v; }); }, 2, 1234},
    {"aht20", [] { return aht20.begin(); }, [] { return of(aht20.read(), [](auto& m) { return m.temperature_c * 10; }); }, 1, 235},
    {"bh1750", [] { return bh1750.begin() && ready(bh1750, 400); }, [] { return of(bh1750.read(), [](float v) { return v; }); }, 2, 420},
    {"bme280", [] { return bme280.begin(); }, [] { return of(bme280.read(), [](auto& m) { return m.temperature_c * 10; }); }, 1, 235},
    {"drv8830", [] { return drv8830.begin(); }, [] { return of(drv8830.faults(), [](auto& f) { return f.any(); }); }, 0, 0},
    {"ds3231", [] { return ds3231.begin(); }, [] { return of(ds3231.temperature_c(), [](float v) { return v * 4; }); }, 0, 94},
    {"eeprom24", [] { return eeprom24.begin() && eeprom24.write(0, uint8_t(77)); },
     [] {
       uint8_t b = 0;
       if (eeprom24.read(0, b) && b == 0xFF) eeprom24.write(0, uint8_t(77));   // plugged in late: still empty
       return eeprom24.read(0, b) ? Value(b) : std::nullopt;
     }, 0, 77},
    {"ina219", [] { return ina219.begin(); }, [] { vr::delay_ms(2); return of(ina219.read(), [](auto& m) { return m.current_ma; }); }, 1, 250},
    {"ina226", [] { return ina226.begin(); }, [] { vr::delay_ms(80); return of(ina226.read(), [](auto& m) { return m.current_ma; }); }, 1, 250},
    {"lcd1602", [] { return lcd1602.begin(); }, [] { return done(lcd1602.set_cursor(0, 0) && lcd1602.print("hello")); }, 0, 1},
    {"lis2dw12", [] { return lis2dw12.begin() && ready(lis2dw12, 100); }, [] { return of(lis2dw12.read(), [](auto& m) { return m.z_mg; }); }, 2, 600},
    {"lis3dh", [] { return lis3dh.begin() && ready(lis3dh, 100); }, [] { return of(lis3dh.read(), [](auto& m) { return m.z_mg; }); }, 2, 600},
    {"lsm6dso", [] { return lsm6dso.begin() && ready(lsm6dso, 100); }, [] { return of(lsm6dso.read(), [](auto& m) { return m.az_mg; }); }, 2, 600},
    {"mcp23008", [] { return mcp23008.begin(); }, [] { return of(mcp23008.read_port(), [](uint8_t v) { return v; }); }, 0, 165},
    {"mcp23017", [] { return mcp23017.begin(); }, [] { return of(mcp23017.read_port(), [](uint16_t v) { return v; }); }, 0, 15525},
    {"mcp4725", [] { return mcp4725.begin(); }, [] { return done(mcp4725.write(1000)); }, 0, 1},
    {"mpu6050", [] { const bool ok = mpu6050.begin(); vr::delay_ms(40); return ok; },
     [] { return of(mpu6050.read(), [](auto& m) { return m.az_mg; }); }, 2, 600},
    {"pca9555", [] { return pca9555.begin(); }, [] { return of(pca9555.read_port(), [](uint16_t v) { return v; }); }, 0, 15525},
    {"pca9685", [] { return pca9685.begin(); }, [] { return done(pca9685.set_duty_permille(0, 500)); }, 0, 1},
    {"pcf8574", [] { return pcf8574.begin(); }, [] { return of(pcf8574.read(), [](uint8_t v) { return v; }); }, 0, 165},
    {"scd4x", [] { return scd4x.begin() && ready(scd4x, 6000); }, [] { return of(scd4x.read(), [](auto& m) { return m.co2_ppm; }); }, 1, 850},
    {"sht3x", [] { return sht3x.begin(); }, [] { return of(sht3x.read(), [](auto& m) { return m.temperature_c * 10; }); }, 1, 235},
    {"sht4x", [] { return sht4x.begin(); }, [] { return of(sht4x.read(), [](auto& m) { return m.temperature_c * 10; }); }, 1, 235},
    {"ssd1306", [] { return ssd1306.begin(); }, [] { ssd1306.clear(); ssd1306.print("hello"); return done(ssd1306.display()); }, 0, 1},
    {"tca9548a", [] { return tca9548a.begin(); }, [] { if (!tca9548a.select(2)) return Value(); return of(tca9548a.read(), [](uint8_t v) { return v; }); }, 0, 4},
    {"max31855", [] { return max31855.begin(); },
     [] { const auto m = max31855.read(); return m && m->fault == Max31855::Fault::None ? Value(int32_t(m->thermocouple_c * 4)) : std::nullopt; }, 0, 493},
    {"max6675", [] { return max6675.begin(); }, [] { return of(max6675.read(), [](float v) { return v * 4; }); }, 0, 1201},
    {"mcp23s17", [] { return mcp23s17.begin(); }, [] { return of(mcp23s17.read_port(), [](uint16_t v) { return v; }); }, 0, 15525},
    {"mcp3008", [] { return mcp3008.begin(); }, [] { return of(mcp3008.read_raw(0), [](uint16_t v) { return v; }); }, 1, 512},
    {"mfrc522", [] { return mfrc522.begin(); }, [] { return of(mfrc522.read(), [](auto& c) { return c.uid[0] << 8 | c.uid[1]; }); }, 0, 1185},
    {"xpt2046", [] { return xpt2046.begin(); }, [] { return of(xpt2046.read(), [](auto& t) { return t.raw.x; }); }, 8, 2048},
    {"max31865", [] { return max31865.begin(); },
     [] { const auto m = max31865.read(); return m && m->fault == Max31865::Fault::None ? Value(int32_t(m->temperature_c * 10)) : std::nullopt; }, 1, 1000},
    {"ads1220", [] { return ads1220.begin(); }, [] { return of(ads1220.read_diff_mv(Ads1220::Pair::a0a1), [](float v) { return v * 100; }); }, 1, 1000},
    {"w25q", [] { return w25q.begin() && w25q.erase(0, W25q::kSector) && w25q.write(0, uint8_t(77)); },
     [] {
       uint8_t b = 0;
       if (w25q.read(0, b) && b == 0xFF) w25q.write(0, uint8_t(77));   // plugged in late: still empty
       return w25q.read(0, b) ? Value(b) : std::nullopt;
     }, 0, 77},
    {"max17048", [] { return max17048.begin() && ready(max17048, 1500); }, [] { return of(max17048.read(), [](auto& m) { return m.charge_pct * 10; }); }, 0, 425},
};

bool right(const Dut& d, const Value& v) { return v && *v - d.want <= d.slack && d.want - *v <= d.slack; }
void say(const char* round, const Dut& d, const Value& v) {
  vr::log::info("F%s %s %s %d", round, d.name, v ? "ok" : "err", int(v.value_or(0)));
}
}  // namespace

VR_APP() {
  bool level = step.read();
  for (unsigned round = 1; round <= 4; ++round) {
    vr::log::info("waiting for round %u", round);
    while (step.read() == level) vr::delay_ms(1);
    level = !level;
    unsigned bad = 0;
    for (Dut& d : duts) {
      if (round == 1) {
        const Value v = d.begin() ? d.read() : std::nullopt;
        say("1", d, v);
        bad += !right(d, v);
      } else if (round == 2) {
        const Value v = d.read(), b = done(d.begin());
        say("2", d, v);
        say("2b", d, b);
        bad += v.has_value() + b.has_value();
      } else if (round == 3) {
        const uint32_t t0 = vr::millis();
        Value v = d.read();
        while (!v && vr::millis() - t0 < 7000) {
          vr::delay_ms(20);
          v = d.read();
        }
        if (v) say("3", d, v);
        const uint32_t ms = vr::millis() - t0;
        if (!v) say("3b", d, v = d.begin() ? d.read() : std::nullopt);
        vr::log::info("F3 %s took %u ms", d.name, unsigned(ms));
        bad += !right(d, v);
      } else {
        unsigned wrong = 0, none = 0;
        for (int k = 0; k < 10; ++k) {
          const Value v = d.read();
          none += !v;
          wrong += v && !right(d, v);
        }
        vr::log::info("F4 %s wrong %u refused %u", d.name, wrong, none);
      }
    }
    vr::log::info("F%u done bad %u", round, bad);
  }
}
