// nRF52840 DK: the modem on UARTE1 (the console is UARTE0, wired to the DK's USB interface).
#pragma once
#include <verino.h>
namespace pins {
constexpr vr::UartBus UART_MODEM{1, 1 * 32 + 2, 1 * 32 + 1};   // TX=P1.02 (D1), RX=P1.01 (D0)
}  // namespace pins
