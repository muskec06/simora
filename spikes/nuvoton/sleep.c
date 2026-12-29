// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// A sensor node on the M031: power-down between two readings, TIMER0 on the 38.4 kHz LIRC wakes it four times a second, a byte on UART0 (PB12, PB13) wakes it too.
// Each -D does one thing wrong: HIRC_TIMER leaves the timer on a clock that stops in power-down, KEEP_FLAG does not clear the timer's wake flag, LOCKED enters with the
// registers locked, so that PDEN is not taken, NO_COMP does not set UART_DWKCOMP: the byte that wakes the chip is lost.
// LIRC_UART is another way, no mistake: the UART runs on the LIRC and receives in power-down; four bytes wake the chip, or fewer after a pause. NO_PAUSE forgets the pause.
#include <stdio.h>
#include "NuMicro.h"

static volatile int ticks, called, heard = -1;

void TMR0_IRQHandler(void)
{
    TIMER_ClearIntFlag(TIMER0);
#ifndef KEEP_FLAG
    TIMER_ClearWakeupFlag(TIMER0);
#endif
    ticks++;
}

void UART02_IRQHandler(void)
{
    if (UART_GET_INT_FLAG(UART0, UART_INTSTS_WKINT_Msk)) {
        UART_ClearIntFlag(UART0, UART_INTSTS_WKINT_Msk);
        called = 1;
    }
    while (!UART_GET_RX_EMPTY(UART0))
        heard = UART_READ(UART0);
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableXtalRC(CLK_PWRCTL_LIRCEN_Msk);
    CLK_WaitClockReady(CLK_STATUS_LIRCSTB_Msk);
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
#ifdef LIRC_UART
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_LIRC, CLK_CLKDIV0_UART0(1));
#endif
    CLK_EnableModuleClock(TMR0_MODULE);
#ifdef HIRC_TIMER
    CLK_SetModuleClock(TMR0_MODULE, CLK_CLKSEL1_TMR0SEL_HIRC, 0);
#else
    CLK_SetModuleClock(TMR0_MODULE, CLK_CLKSEL1_TMR0SEL_LIRC, 0);
#endif
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    UART_Open(UART0, 9600);
    setvbuf(stdout, NULL, _IONBF, 0);
#ifdef LIRC_UART
    UART0->BRCOMP = 0x80000001;              // 38400 / 9600 as in Nuvoton's UART_Wakeup
    UART0->FIFO = (UART0->FIFO & ~UART_FIFO_RFITL_Msk) | UART_FIFO_RFITL_4BYTES;
    UART0->WKCTL = UART_WKCTL_WKRFRTEN_Msk;
#ifndef NO_PAUSE
    UART0->WKCTL |= UART_WKCTL_WKTOUTEN_Msk;
#endif
    UART_SetTimeoutCnt(UART0, 40);           // bits: 4 ms
    UART_EnableInt(UART0, UART_INTEN_RXTOIEN_Msk);
#else
    UART0->WKCTL = UART_WKCTL_WKDATEN_Msk;
#endif
#if !defined(NO_COMP) && !defined(LIRC_UART)
    UART0->DWKCOMP = 0x9C2;                  // 52 us of 48 MHz until HIRC runs, as in Nuvoton's UART_Wakeup
#endif
    UART_EnableInt(UART0, UART_INTEN_WKIEN_Msk | UART_INTEN_RDAIEN_Msk);
    NVIC_EnableIRQ(UART02_IRQn);
    TIMER_Open(TIMER0, TIMER_PERIODIC_MODE, 4);
    TIMER_EnableWakeup(TIMER0);
    TIMER_EnableInt(TIMER0);
    NVIC_EnableIRQ(TMR0_IRQn);
    printf("node ready\n");
    TIMER_Start(TIMER0);

    for (int seen = 0;;) {
        UART_WAIT_TX_EMPTY(UART0);
#ifdef LOCKED
        SYS_LockReg();
#endif
        CLK_PowerDown();
        if (called) {                        // only the start bit is in: stay awake for the rest, 1 ms
            called = 0;
            CLK_SysTickDelay(2000);
        }
        if (heard >= 0) {
            printf("heard %c\n", heard);
            heard = -1;
        } else if (ticks != seen) {
            seen = ticks;
            printf("reading %d\n", seen);
        }
    }
}
