// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// A Modbus RTU master on UART1 (RXD PA2, TXD PA3) at 9600 8E1 with an RS-485 transceiver whose DE and /RE are on PA0, the UART's nRTS: the UART turns the driver on for its
// own bytes (AUD). The receive time-out of 3.5 characters ends the answer (shorter than the FIFO level of 14). Console on UART0 (PB12, PB13).
// SOFT_DE is another way, no mistake: PA0 is a plain output that waits for the last stop bit. EARLY_DE waits for the empty FIFO only and cuts the last byte off.
#include <stdio.h>
#include "NuMicro.h"

static volatile int length, done;
static uint8_t answer[32];

void UART13_IRQHandler(void)
{
    uint32_t why = UART1->INTSTS;
    while (!UART_GET_RX_EMPTY(UART1)) {
        uint8_t c = UART_READ(UART1);
        if (length < (int)sizeof answer)
            answer[length++] = c;
    }
    if (why & UART_INTSTS_RXTOINT_Msk)
        done = 1;
}

static uint16_t crc16(const uint8_t *p, int n)
{
    uint16_t c = 0xFFFF;
    while (n--) {
        c ^= *p++;
        for (int i = 0; i < 8; i++)
            c = c & 1 ? c >> 1 ^ 0xA001 : c >> 1;
    }
    return c;
}

static int read_input(uint8_t unit, uint16_t start)      // one input register, -1: no good answer
{
    uint8_t ask[8] = {unit, 4, start >> 8, start & 0xFF, 0, 1};
    uint16_t c = crc16(ask, 6);
    ask[6] = c & 0xFF;
    ask[7] = c >> 8;
    length = done = 0;
#if defined(SOFT_DE) || defined(EARLY_DE)
    PA0 = 1;
#endif
    UART_Write(UART1, ask, sizeof ask);
#ifdef SOFT_DE
    UART_WAIT_TX_EMPTY(UART1);                           // the last stop bit is out
    PA0 = 0;
#endif
#ifdef EARLY_DE
    while (!(UART1->FIFOSTS & UART_FIFOSTS_TXEMPTY_Msk)) // the FIFO is empty, the last byte is still in the shift register
        ;
    PA0 = 0;
#endif
    for (int ms = 0; ms < 100 && !done; ms++)
        CLK_SysTickDelay(1000);
    if (!done || length != 7 || answer[0] != unit || crc16(answer, 5) != (answer[5] | answer[6] << 8))
        return -1;
    return answer[3] << 8 | answer[4];
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_EnableModuleClock(UART1_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_SetModuleClock(UART1_MODULE, CLK_CLKSEL1_UART1SEL_HIRC, CLK_CLKDIV0_UART1(1));
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPA_MFPL = SYS_GPA_MFPL_PA2MFP_UART1_RXD | SYS_GPA_MFPL_PA3MFP_UART1_TXD;
    UART_Open(UART0, 115200);
    UART_Open(UART1, 9600);
    UART_SetLine_Config(UART1, 9600, UART_WORD_LEN_8, UART_PARITY_EVEN, UART_STOP_BIT_1);
#if defined(SOFT_DE) || defined(EARLY_DE)
    PA0 = 0;
    GPIO_SetMode(PA, BIT0, GPIO_MODE_OUTPUT);
#else
    SYS->GPA_MFPL |= SYS_GPA_MFPL_PA0MFP_UART1_nRTS;
    UART1->MODEM &= ~UART_MODEM_RTSACTLV_Msk;            // nRTS is high while it sends
    UART_SelectRS485Mode(UART1, UART_ALTCTL_RS485AUD_Msk, 0);
#endif
    UART_SetTimeoutCnt(UART1, 39);                       // bits: 3.5 characters of 11
    UART1->FIFO = (UART1->FIFO & ~UART_FIFO_RFITL_Msk) | UART_FIFO_RFITL_14BYTES;   // the time-out needs a byte in the FIFO: an interrupt per byte would leave none
    UART_EnableInt(UART1, UART_INTEN_RDAIEN_Msk | UART_INTEN_RXTOIEN_Msk);
    NVIC_EnableIRQ(UART13_IRQn);
    SYS_LockReg();

    for (;;) {
        int v = read_input(1, 0);
        if (v < 0)
            printf("no answer from the meter\n");
        else
            printf("%d.%d V\n", v / 10, v % 10);
        CLK_SysTickDelay(300000);
    }
}
