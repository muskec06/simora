// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The M031's PDMA the way products use it, with the driver functions of Nuvoton's package:
// - channel 0 takes the console's bytes; its time-out (2 ms without a byte) ends a telegram of any length, channel 2 sends it back
// - channel 1 carries the ADC's results of PB0 to PB3 into two buffers in turn (a ring of two tables), the interrupt adds each up
// The CPU sleeps in between. Each -D does one thing wrong.
#include "NuMicro.h"

typedef struct { uint32_t ctl, src, dest, next; } table_t;

#define SCANS 64
static table_t ring[2];
static uint16_t half[2][4 * SCANS];
static uint8_t in[64], out[80];
static volatile uint32_t length, mean[4], rounds;

static void listen(void)
{
    PDMA_SetTransferCnt(PDMA, 0, PDMA_WIDTH_8, sizeof in);
    PDMA_SetTransferMode(PDMA, 0, PDMA_UART0_RX, 0, 0);
}

void PDMA_IRQHandler(void)
{
    if (PDMA_GET_TD_STS(PDMA) & BIT1) {
        PDMA_CLR_TD_FLAG(PDMA, BIT1);
        const uint16_t *full = half[rounds++ & 1];
        for (int c = 0; c < 4; c++) {
            uint32_t sum = 0;
            for (int i = 0; i < SCANS; i++) sum += full[4 * i + c] & 0xFFF;
            mean[c] = sum / SCANS;
        }
    }
    if (PDMA_GET_INT_STATUS(PDMA) & PDMA_INTSTS_REQTOF0_Msk) {
        PDMA_SetTimeOut(PDMA, 0, 0, 0);
        PDMA_CLR_TMOUT_FLAG(PDMA, 0);
        length = sizeof in - 1 - (PDMA->DSCT[0].CTL >> PDMA_DSCT_CTL_TXCNT_Pos);
        PDMA_SetTimeOut(PDMA, 0, 1, 375);
    }
}

static void send(uint32_t n)
{
    while (PDMA->DSCT[2].CTL & PDMA_DSCT_CTL_OPMODE_Msk) {}
    PDMA_SetTransferCnt(PDMA, 2, PDMA_WIDTH_8, n);
    PDMA_SetTransferMode(PDMA, 2, PDMA_UART0_TX, 0, 0);
}

static uint32_t put(uint32_t n, const char *text)
{
    while (*text) out[n++] = *text++;
    return n;
}

static uint32_t number(uint32_t n, uint32_t v)
{
    for (uint32_t d = 1000; d; d /= 10) if (v >= d || d == 1) out[n++] = '0' + v / d % 10;
    return n;
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(ADC_MODULE);
    CLK_SetModuleClock(ADC_MODULE, CLK_CLKSEL2_ADCSEL_PCLK1, CLK_CLKDIV0_ADC(48));
#ifndef NO_CLOCK
    CLK_EnableModuleClock(PDMA_MODULE);
#endif
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPB_MFPL = SYS_GPB_MFPL_PB0MFP_ADC0_CH0 | SYS_GPB_MFPL_PB1MFP_ADC0_CH1 | SYS_GPB_MFPL_PB2MFP_ADC0_CH2 | SYS_GPB_MFPL_PB3MFP_ADC0_CH3;
    GPIO_DISABLE_DIGITAL_PATH(PB, BIT0 | BIT1 | BIT2 | BIT3);
    SystemCoreClockUpdate();
    UART_Open(UART0, 115200);

    PDMA_Open(PDMA, BIT0 | BIT1 | BIT2);
    PDMA_SetTransferAddr(PDMA, 0, (uint32_t)&UART0->DAT, PDMA_SAR_FIX, (uint32_t)in, PDMA_DAR_INC);
    PDMA_SetBurstType(PDMA, 0, PDMA_REQ_SINGLE, 0);
    listen();
#ifdef NO_REQUEST
    PDMA->REQSEL0_3 &= ~PDMA_REQSEL0_3_REQSRC0_Msk;
#endif
    PDMA->TOUTPSC = 0;                                          // 48 MHz / 256: 375 counts are 2 ms
    PDMA_SetTimeOut(PDMA, 0, 1, 375);
    PDMA->TOUTIEN = BIT0;

#ifdef BURST
    PDMA_SetBurstType(PDMA, 2, PDMA_REQ_BURST, PDMA_BURST_128);
#else
    PDMA_SetBurstType(PDMA, 2, PDMA_REQ_SINGLE, 0);
#endif
    PDMA_SetTransferAddr(PDMA, 2, (uint32_t)out, PDMA_SAR_INC, (uint32_t)&UART0->DAT, PDMA_DAR_FIX);

    for (int i = 0; i < 2; i++) {
        ring[i].ctl = (4 * SCANS - 1) << PDMA_DSCT_CTL_TXCNT_Pos | PDMA_WIDTH_16 | PDMA_SAR_FIX | PDMA_DAR_INC | PDMA_REQ_SINGLE | PDMA_OP_SCATTER;
        ring[i].src = (uint32_t)&ADC->ADPDMA;
#ifdef CROOKED
        ring[i].dest = (uint32_t)half[i] + 1;
#else
        ring[i].dest = (uint32_t)half[i];
#endif
        ring[i].next = (uint32_t)&ring[1 - i] - PDMA->SCATBA;
    }
    PDMA_SetTransferMode(PDMA, 1, PDMA_ADC_RX, 1, (uint32_t)&ring[0]);
    PDMA_EnableInt(PDMA, 1, PDMA_INT_TRANS_DONE);
    NVIC_EnableIRQ(PDMA_IRQn);

    UART_ENABLE_INT(UART0, UART_INTEN_RXPDMAEN_Msk | UART_INTEN_TXPDMAEN_Msk);
    ADC_POWER_ON(ADC);
    ADC_Open(ADC, ADC_ADCR_DIFFEN_SINGLE_END, ADC_ADCR_ADMD_CONTINUOUS, BIT0 | BIT1 | BIT2 | BIT3);
#ifndef NO_PTEN
    ADC_ENABLE_PDMA(ADC);
#endif
    ADC_START_CONV(ADC);
    SYS_LockReg();
    send(put(0, "dma\r\n"));

    for (;;) {
        __WFI();
        if (length == 0) continue;
        uint32_t n = put(0, "got ");
        n = number(n, length);
        n = put(n, ": ");
        for (uint32_t i = 0; i < length; i++) out[n++] = in[i];
        for (int c = 0; c < 4; c++) n = number(put(n, " "), mean[c]);
        length = 0;
        listen();
        send(put(n, "\r\n"));
    }
}
