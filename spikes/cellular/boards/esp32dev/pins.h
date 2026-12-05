// ESP32-DevKitC: the modem on UART2 (the console stays on UART0).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{2, 17, 16};   // U2TXD=GPIO17, U2RXD=GPIO16
}  // namespace pins
