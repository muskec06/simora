// Arduino Zero: the modem on SERCOM0, the header's D1 and D0 (the console is SERCOM5, the programming port).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{0, 10, 11};   // TX=PA10, RX=PA11
}  // namespace pins
