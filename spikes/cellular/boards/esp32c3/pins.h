// ESP32-C3 and C6: the modem on UART1 (the console stays on UART0).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{1, 4, 5};   // U1TXD=GPIO4, U1RXD=GPIO5
}  // namespace pins
