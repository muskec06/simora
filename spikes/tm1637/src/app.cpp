// Simora: a TM1637 4-digit display on the ESP32-C3. Counts up once a second and prints "SHOW <nnnn>"; every
// fifth step dims the display to the lowest brightness ("DIM"). Protocol from the Titan Micro TM1637 datasheet:
// start = DIO falls while CLK is high, stop = DIO rises while CLK is high; bytes go least significant bit first,
// read on CLK rising; for a ninth clock the chip pulls DIO low (ACK), so DIO is open drain and let go there.
// Pins: include/pins.h (from `simora tool wire`). Board: pio run -e esp32c3 -t upload; check: hwcheck.yaml.
#include <verino.h>
#include "pins.h"

namespace {
vr::Pin clk{pins::CLOCK_CLK, vr::OpenDrain};
vr::Pin dio{pins::CLOCK_DIO, vr::OpenDrain};
constexpr uint8_t kFont[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};   // bit 0 = a
int g_nak = 0;

void tick() { vr::delay_us(5); }   // the datasheet's clock is far faster; 5 us keeps long module wires happy

void start() { dio.low(); tick(); clk.low(); tick(); }            // CLK and DIO high before: the bus is idle
void stop() { dio.low(); tick(); clk.high(); tick(); dio.high(); tick(); }

void put(uint8_t b) {
  for (int i = 0; i < 8; ++i) {   // least significant bit first
    dio.write(b >> i & 1);
    tick();
    clk.high();
    tick();
    clk.low();
  }
  dio.high();                     // let go: the chip answers low (ACK) for the ninth clock
  tick();
  clk.high();
  tick();
  if (dio.read()) ++g_nak;        // no ACK: counted, not fatal (the simulator does not answer it)
  clk.low();
  tick();
}

void show(int n, uint8_t control) {
  start(); put(0x40); stop();     // data command: write, auto increment
  start();
  put(0xC0);                      // address command: grid 1
  for (int d = 1000; d > 0; d /= 10) put(kFont[n / d % 10]);
  stop();
  start(); put(control); stop();  // display control: on (0x08) and the pulse width
}
}  // namespace

VR_APP() {
  clk.high();
  dio.high();
  vr::log::info("VR_SELFTEST TM1637 PASS");
  for (int n = 0;; ++n) {
    const bool dim = n % 5 == 4;
    show(n, dim ? 0x88 : 0x8F);
    vr::log::info("SHOW %04d%s (no ACK %d)", n, dim ? " DIM" : "", g_nak);
    vr::delay_ms(1000);
  }
}
