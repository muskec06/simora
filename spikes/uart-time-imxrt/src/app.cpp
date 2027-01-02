// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora phase 48/02. 96 bytes of 10 bits at 9600 baud are 100 ms; write() is done when the last two are still to come (the data register and the shift register),
// 2.08 ms earlier. Then what comes in is counted. BROKEN looks at the receiver without its interrupt, every 50 ms: all but the first byte are lost.
#include <verino.h>
#ifdef BROKEN
#include <fsl_device_registers.h>
#endif
namespace {
vr::Uart line{{1, 12, 13}, 9600};   // LPUART1, the console of the EVK: TX GPIO1_IO12, RX GPIO1_IO13; the log goes at 9600 baud too
}
VR_APP() {
  if (line.begin() != vr::Err::Ok) vr::log::fatal("no LPUART1");
#ifdef BROKEN
  NVIC_DisableIRQ(LPUART1_IRQn);
#endif
  uint8_t out[96];
  for (size_t i = 0; i < sizeof out; ++i) out[i] = uint8_t('0' + i % 10);
  out[94] = 13;
  out[95] = 10;
  const uint32_t t0 = vr::micros();
  line.write(out, sizeof out);
  const uint32_t room = vr::micros() - t0;
  const vr::Err done = line.flush(500);
  vr::log::info("96 bytes: room after %u us, on the line for %u us%s", unsigned(room), unsigned(vr::micros() - t0), done == vr::Err::Ok ? "" : ", never done");
  for (;;) {
    vr::delay_ms(50);
#ifdef BROKEN
    NVIC_EnableIRQ(LPUART1_IRQn);
    NVIC_DisableIRQ(LPUART1_IRQn);
#endif
    uint8_t in[64];
    const size_t n = line.read(in, sizeof in - 1);
    if (!n) continue;
    in[n] = 0;
    vr::log::info("heard %u: %s", unsigned(n), reinterpret_cast<char*>(in));
  }
}
