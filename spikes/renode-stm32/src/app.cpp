// Runs under Renode (tests/renode/run.sh). Each check logs "RENODE <name> PASS|FAIL <detail>" on the
// log UART; the last line is "RENODE DONE <passed>/<total>". SPI2 has Renode's SPILoopback attached,
// so what is sent comes back; USART2 receives bytes the script writes.
#include <verino.h>
#include <string.h>

namespace {
constexpr vr::SpiBus kSpi2{2, 1 * 16 + 13, 1 * 16 + 15, 1 * 16 + 14};   // SCK PB13, MOSI PB15, MISO PB14
constexpr vr::PinId kCs = 1 * 16 + 12;                                   // PB12
constexpr vr::UartBus kUart2{2, 0 * 16 + 2, 0 * 16 + 3};

vr::Spi spi{kSpi2};
vr::Uart uart{kUart2, 115200};
volatile uint32_t ticks = 0;
vr::Timer tick{vr::khz(1), [](void*) { ticks = ticks + 1; }};

uint8_t big[70000];
uint8_t tx[300], rx[300];
int passed = 0, total = 0;

void check(const char* name, bool ok, const char* fmt = "", unsigned a = 0, unsigned b = 0) {
  char detail[64];
  vr::format(detail, sizeof detail, fmt, a, b);
  vr::log::info("RENODE %s %s %s", name, ok ? "PASS" : "FAIL", detail);
  total++;
  passed += ok;
}

void fill(uint8_t* p, size_t n, uint8_t seed) {
  for (size_t i = 0; i < n; ++i) p[i] = uint8_t(seed + i * 7 + (i >> 8));
}
size_t first_diff(const uint8_t* a, const uint8_t* b, size_t n) {
  for (size_t i = 0; i < n; ++i)
    if (a[i] != b[i]) return i;
  return n;
}
}  // namespace

VR_APP() {
  vr::Pin cs{kCs, vr::Output};
  cs.write(true);

  // 1. Short duplex: the register loop.
  fill(tx, 8, 1);
  memset(rx, 0, 8);
  vr::Err e = spi.transfer(kCs, vr::mhz(1), vr::SpiMode0, tx, 8, rx, 8, true);
  check("spi_poll_8", e == vr::Err::Ok && first_diff(tx, rx, 8) == 8, "err %u diff@%u", unsigned(e), unsigned(first_diff(tx, rx, 8)));

  // 2. 300 bytes duplex (DMA on hardware; the register loop under Renode).
  fill(tx, 300, 2);
  memset(rx, 0, 300);
  e = spi.transfer(kCs, vr::mhz(8), vr::SpiMode0, tx, 300, rx, 300, true);
  check("spi_300", e == vr::Err::Ok && first_diff(tx, rx, 300) == 300, "err %u diff@%u", unsigned(e), unsigned(first_diff(tx, rx, 300)));

  // 3. Write 100, then read 100: the read sends 0xFF, which the loopback returns.
  memset(rx, 0, 300);
  e = spi.transfer(kCs, vr::mhz(8), vr::SpiMode0, tx, 100, rx, 100);
  bool ff = true;
  for (int i = 0; i < 100; ++i) ff = ff && rx[i] == 0xFF;
  check("spi_write_read", e == vr::Err::Ok && ff, "err %u rx0 %u", unsigned(e), rx[0]);

  // 4. 31 bytes (just under DMA) and 32 bytes (just DMA).
  for (size_t n : {size_t(31), size_t(32)}) {
    fill(tx, n, uint8_t(n));
    memset(rx, 0, n);
    e = spi.transfer(kCs, vr::mhz(8), vr::SpiMode0, tx, n, rx, n, true);
    check(n == 31 ? "spi_31" : "spi_32", e == vr::Err::Ok && first_diff(tx, rx, n) == n, "err %u", unsigned(e));
  }

  // 5. 70 000 bytes in place (on hardware: two DMA chunks, 65 535 + 4 465).
  fill(big, sizeof big, 3);
  e = spi.transfer(kCs, vr::mhz(21), vr::SpiMode0, big, sizeof big, big, sizeof big, true);
  bool same = true;
  size_t at = 0;
  for (size_t i = 0; i < sizeof big && same; ++i) {
    same = big[i] == uint8_t(3 + i * 7 + (i >> 8));
    at = i;
  }
  check("spi_70000", e == vr::Err::Ok && same, "err %u diff@%u", unsigned(e), same ? 70000u : unsigned(at));

  // 6. UART receive: the script writes "verino\n" into USART2 after 300 ms.
  char line[32];
  uint32_t start = vr::millis();
  bool got = false;
  while (!got && vr::millis() - start < 2000) got = uart.read_line(line, sizeof line);
  check("uart_rx_line", got && strcmp(line, "verino") == 0, "got %u len %u", unsigned(got), unsigned(got ? strlen(line) : 0));

  // 7. Timer: callbacks run (Renode clocks its timers at 10 MHz, not the 100 MHz the firmware assumes,
  // so the count is a tenth of real hardware; the check only asks for a steady rate).
  uint32_t t0 = ticks;
  vr::delay_ms(200);
  uint32_t n200 = ticks - t0;
  vr::delay_ms(200);
  uint32_t n400 = ticks - t0;
  check("timer_runs", n200 > 0 && n400 >= 2 * n200 - 2 && n400 <= 2 * n200 + 2, "%u then %u", unsigned(n200), unsigned(n400));

  vr::log::info("RENODE DONE %d/%d", passed, total);
  for (;;) {}
}
