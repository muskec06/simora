// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// One of many on an RS-485 line with nine-bit frames: UART1 (RXD PA2) runs at 9600 on the 38.4 kHz LIRC and listens for its own address, 0x11, while the chip is in
// power-down (AAD); what is sent to others wakes nobody. NO_WAKE forgets WKRS485EN: the bytes come in, the chip sleeps on. Console on UART0 (PB12, PB13).
#include <stdio.h>
#include "NuMicro.h"

static volatile int length, done;
static uint8_t got[16];

void UART13_IRQHandler(void)
{
    uint32_t why = UART1->INTSTS;
    UART1->WKSTS = UART1->WKSTS;
    UART1->FIFOSTS = UART_FIFOSTS_ADDRDETF_Msk;
    if (why & UART_INTSTS_RXTOINT_Msk) {
        while (!UART_GET_RX_EMPTY(UART1)) {
            uint8_t c = UART_READ(UART1);
            if (length < (int)sizeof got)
                got[length++] = c;
        }
        done = 1;
    }
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableXtalRC(CLK_PWRCTL_LIRCEN_Msk);
    CLK_WaitClockReady(CLK_STATUS_LIRCSTB_Msk);
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_EnableModuleClock(UART1_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_SetModuleClock(UART1_MODULE, CLK_CLKSEL1_UART1SEL_LIRC, CLK_CLKDIV0_UART1(1));
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPA_MFPL = SYS_GPA_MFPL_PA2MFP_UART1_RXD | SYS_GPA_MFPL_PA3MFP_UART1_TXD;
    UART_Open(UART0, 115200);
    UART_Open(UART1, 9600);
    setvbuf(stdout, NULL, _IONBF, 0);
    UART_SetLine_Config(UART1, 9600, UART_WORD_LEN_8, UART_PARITY_EVEN, UART_STOP_BIT_1);
    UART_SelectRS485Mode(UART1, UART_ALTCTL_RS485AAD_Msk | UART_ALTCTL_ADDRDEN_Msk, 0x11);
    UART1->FIFO = (UART1->FIFO & ~UART_FIFO_RFITL_Msk) | UART_FIFO_RFITL_14BYTES;
#ifndef NO_WAKE
    UART1->WKCTL = UART_WKCTL_WKRS485EN_Msk;
#endif
    UART_SetTimeoutCnt(UART1, 40);
    UART_EnableInt(UART1, UART_INTEN_WKIEN_Msk | UART_INTEN_RXTOIEN_Msk);
    NVIC_EnableIRQ(UART13_IRQn);
    printf("address 0x11 listens\n");

    for (int wakes = 0;;) {
        UART_WAIT_TX_EMPTY(UART0);
        CLK_PowerDown();
        wakes++;
        for (int ms = 0; ms < 30 && !done; ms++)
            CLK_SysTickDelay(1000);
        printf("wake %d:", wakes);
        for (int i = 0; i < length; i++)
            printf(" %02x", got[i]);
        printf("\n");
        length = done = 0;
    }
}
