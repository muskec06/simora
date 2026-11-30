// BLE UART (ESP32, ESP32-C3, ESP32-S3): a serial line over BLE (Nordic UART Service). Each line the phone
// writes is logged and sent back as "echo: <line>"; while a phone is connected a tick goes out every 2 s.
// In the workbench the BLE panel is the phone: Connect, then send a line. On hardware use any BLE UART app
// (nRF Connect, Serial Bluetooth Terminal). From Verino's examples/ble_uart.
#include <verino.h>
#include <verino_ble.h>

namespace {
volatile int g_change = -1;   // set from the BLE task, handled in the main loop
}

VR_APP() {
  if (vr::ble::begin("verino-ble") != vr::Err::Ok) vr::log::fatal("BLE did not start");
  vr::ble::on_change([](bool up) { g_change = up ? 1 : 0; });
  char line[96];
  size_t len = 0;
  vr::Every every{2000};
  unsigned ticks = 0;
  for (;;) {
    if (g_change >= 0) {
      vr::log::info("BLE %s", g_change ? "phone connected" : "phone gone");
      g_change = -1;
    }
    char c;
    while (vr::ble::read(&c, 1)) {
      if (c == '\n' || c == '\r') {
        if (!len) continue;
        line[len] = 0;
        vr::log::info("BLE got %s", line);
        char reply[112];
        vr::format(reply, sizeof(reply), "echo: %s\n", line);
        vr::ble::print(reply);
        len = 0;
      } else if (len < sizeof(line) - 1) {
        line[len++] = c;
      }
    }
    if (every && vr::ble::connected()) {
      char tick[24];
      vr::format(tick, sizeof(tick), "tick %u\n", ++ticks);
      vr::ble::print(tick);
    }
    vr::delay_ms(10);
  }
}
