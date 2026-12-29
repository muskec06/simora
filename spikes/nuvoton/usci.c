// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Both units of the USCI on an M032 of 256 KB and more. USCI1 is an SPI master (PB1 clock, PB2 out, PB3 in, PB5 select) with a W25Q32: its number by bytes, by 16-bit words and
// by PDMA. USCI0 is a UART (PA9 out, PA10 in, PA8 nRTS, PC14 nCTS), wired to UART1 (PA2, PA3, PA0, PA1): 8E1 with flow control, eight bytes against a buffer of two.
// Each -D does one thing wrong; without one the line "usci ok" ends every round.
#include <stdio.h>
#include <string.h>
#include "NuMicro.h"

#ifndef FLASH_MODE
#define FLASH_MODE USPI_MODE_0
#endif

static void pins(void)
{
    SYS->GPB_MFPH = (SYS->GPB_MFPH & ~(SYS_GPB_MFPH_PB12MFP_Msk | SYS_GPB_MFPH_PB13MFP_Msk)) | SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPB_MFPL = SYS_GPB_MFPL_PB1MFP_USCI1_CLK | SYS_GPB_MFPL_PB2MFP_USCI1_DAT0 | SYS_GPB_MFPL_PB5MFP_USCI1_CTL0
#ifndef NO_MISO
        | SYS_GPB_MFPL_PB3MFP_USCI1_DAT1
#endif
        ;
    SYS->GPA_MFPL = SYS_GPA_MFPL_PA0MFP_UART1_nRTS | SYS_GPA_MFPL_PA1MFP_UART1_nCTS | SYS_GPA_MFPL_PA2MFP_UART1_RXD | SYS_GPA_MFPL_PA3MFP_UART1_TXD;
    SYS->GPA_MFPH = SYS_GPA_MFPH_PA8MFP_USCI0_CTL1 | SYS_GPA_MFPH_PA9MFP_USCI0_DAT1 | SYS_GPA_MFPH_PA10MFP_USCI0_DAT0;
    SYS->GPC_MFPH = SYS_GPC_MFPH_PC14MFP_USCI0_CTL0;
}

static uint32_t word(uint32_t out)
{
    while (USPI_GET_TX_FULL_FLAG(USPI1));
    USPI_WRITE_TX(USPI1, out);
    while (USPI_GET_RX_EMPTY_FLAG(USPI1));
    return USPI_READ_RX(USPI1);
}

static uint32_t by_words(int bits)
{
    uint32_t got = 0;
    USPI_SET_DATA_WIDTH(USPI1, bits);
    USPI_SET_SS_LOW(USPI1);
    for (int left = 32; left > 0; left -= bits)
        got = got << bits | word(left == 32 ? 0x9Fu << (bits - 8) : 0);
    while (USPI_IS_BUSY(USPI1));
    USPI_SET_SS_HIGH(USPI1);
    return got & 0xFFFFFF;
}

static uint32_t by_dma(void)
{
    static uint8_t out[4] = {0x9F}, in[4];
    memset(in, 0, sizeof in);
    USPI_SET_DATA_WIDTH(USPI1, 8);
    PDMA_Open(PDMA, BIT0 | BIT1);
    PDMA_SetTransferCnt(PDMA, 0, PDMA_WIDTH_8, sizeof in);
    PDMA_SetTransferAddr(PDMA, 0, (uint32_t)&USPI1->RXDAT, PDMA_SAR_FIX, (uint32_t)in, PDMA_DAR_INC);
    PDMA_SetTransferMode(PDMA, 0, PDMA_USCI1_RX, FALSE, 0);
    PDMA_SetBurstType(PDMA, 0, PDMA_REQ_SINGLE, 0);
    PDMA_SetTransferCnt(PDMA, 1, PDMA_WIDTH_8, sizeof out);
    PDMA_SetTransferAddr(PDMA, 1, (uint32_t)out, PDMA_SAR_INC, (uint32_t)&USPI1->TXDAT, PDMA_DAR_FIX);
    PDMA_SetTransferMode(PDMA, 1, PDMA_USCI1_TX, FALSE, 0);
    PDMA_SetBurstType(PDMA, 1, PDMA_REQ_SINGLE, 0);
    USPI_SET_SS_LOW(USPI1);
#ifndef NO_RXPDMA
    USPI_TRIGGER_RX_PDMA(USPI1);
#endif
    USPI_TRIGGER_TX_PDMA(USPI1);
    for (int n = 0; n < 100 && (PDMA_GET_TD_STS(PDMA) & 3) != 3; n++) CLK_SysTickDelay(10);
    PDMA_CLR_TD_FLAG(PDMA, 3);
    while (USPI_IS_BUSY(USPI1));
    USPI_SET_SS_HIGH(USPI1);
    USPI1->PDMACTL = 0;
    USPI_ClearRxBuf(USPI1);
    PDMA_Close(PDMA);
    return (uint32_t)in[1] << 16 | in[2] << 8 | in[3];
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(UART1_MODULE);
    CLK_SetModuleClock(UART1_MODULE, CLK_CLKSEL1_UART1SEL_HIRC, CLK_CLKDIV0_UART1(1));
    CLK_EnableModuleClock(USCI0_MODULE);
#ifndef NO_CLOCK
    CLK_EnableModuleClock(USCI1_MODULE);
#endif
    CLK_EnableModuleClock(PDMA_MODULE);
    pins();
    SYS_LockReg();
    SystemCoreClockUpdate();
    UART_Open(UART0, 115200);
    printf("spi %lu Hz\n", (unsigned long)USPI_Open(USPI1, USPI_MASTER, FLASH_MODE, 8, 8000000));
    USPI_DisableAutoSS(USPI1);
    printf("uart %lu baud\n", (unsigned long)UUART_Open(UUART0, 57600));
    UUART_SetLine_Config(UUART0, 0, UUART_WORD_LEN_8,
#ifdef ODD
                         UUART_PARITY_ODD,
#else
                         UUART_PARITY_EVEN,
#endif
                         UUART_STOP_BIT_1);
#ifdef MSB_FIRST
    UUART0->LINECTL &= ~UUART_LINECTL_LSB_Msk;
#endif
#ifndef NO_FLOW
    UUART_EnableFlowCtrl(UUART0);
#endif
    UART_Open(UART1, 57600);
    UART_SetLine_Config(UART1, 0, UART_WORD_LEN_8, UART_PARITY_EVEN, UART_STOP_BIT_1);
#ifndef NO_FLOW
    UART_EnableFlowCtrl(UART1);
#endif
    UART1->FIFO = (UART1->FIFO & ~UART_FIFO_RTSTRGLV_Msk) | UART_FIFO_RTSTRGLV_14BYTES;     // the eight bytes are read when all are there

    for (;;) {
        static const char out[] = "abcdefgh";
        char there[9] = {0}, back[9] = {0};
        uint32_t id = by_words(8), id16 = by_words(16), dma = by_dma();
        printf("flash %06lx %06lx %06lx\n", (unsigned long)id, (unsigned long)id16, (unsigned long)dma);

        UUART_Write(UUART0, (const uint8_t *)out, 8);       // USCI0 to UART1
        CLK_SysTickDelay(2000);
        for (int n = 0; n < 8 && !UART_GET_RX_EMPTY(UART1); n++) there[n] = (char)UART_READ(UART1);
        UART_Write(UART1, (uint8_t *)out, 8);               // and the other way, eight bytes into two places: nRTS has to hold UART1
        CLK_SysTickDelay(4000);
        for (int n = 0; n < 8; n++) {
            for (int wait = 0; wait < 100 && UUART_GET_RX_EMPTY(UUART0); wait++) CLK_SysTickDelay(10);
            if (!UUART_GET_RX_EMPTY(UUART0)) back[n] = (char)UUART_READ(UUART0);
        }
        uint32_t state = UUART_GET_PROT_STATUS(UUART0) & (UUART_PROTSTS_PARITYERR_Msk | UUART_PROTSTS_FRMERR_Msk);
        UUART_CLR_PROT_INT_FLAG(UUART0, UUART_PROTSTS_PARITYERR_Msk);
        printf("there %s back %s errors %lx uart1 %lx\n", there, back, (unsigned long)state, (unsigned long)(UART1->FIFOSTS & 0x70));
        UART_ClearIntFlag(UART1, UART_INTSTS_RLSINT_Msk);
        printf("usci %s\n", id == 0xEF4016 && id16 == id && dma == id && !strcmp(there, out) && !strcmp(back, out) && !state ? "ok" : "failed");
        CLK_SysTickDelay(100000);
    }
}
