// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// USCI0 as an I2C master (PA10, PA11) and a part that refuses a byte in the middle of a write: a MAX17048 resets at the third byte of FE 54 00, before
// its acknowledge. The unit's NACKIF tells it; -DBLIND is a driver that waits for either flag and never looks which one it was.
#include <stdio.h>
#include "NuMicro.h"

#define GAUGE 0x36

static int step(uint32_t control)   // the next part of a transfer: 1 when its byte was acknowledged
{
    UI2C_SET_CONTROL_REG(UI2C0, control);
    while (!(UI2C0->PROTSTS & (UI2C_PROTSTS_ACKIF_Msk | UI2C_PROTSTS_NACKIF_Msk)));
    int ack = !(UI2C0->PROTSTS & UI2C_PROTSTS_NACKIF_Msk);
    UI2C0->PROTSTS = UI2C_PROTSTS_ACKIF_Msk | UI2C_PROTSTS_NACKIF_Msk;
#ifdef BLIND
    ack = 1;
#endif
    return ack;
}

static int write(const uint8_t *data, int count)   // bytes that the part took
{
    int n = 0;
    UI2C_START(UI2C0);
    while (!(UI2C0->PROTSTS & UI2C_PROTSTS_STARIF_Msk));
    UI2C0->PROTSTS = UI2C_PROTSTS_STARIF_Msk;
    UI2C_SET_DATA(UI2C0, GAUGE << 1);
    if (step(UI2C_CTL_PTRG))
        for (; n < count; n++) {
            UI2C_SET_DATA(UI2C0, data[n]);
            if (!step(UI2C_CTL_PTRG)) break;
        }
    UI2C_SET_CONTROL_REG(UI2C0, UI2C_CTL_PTRG | UI2C_CTL_STO);
    while (!(UI2C0->PROTSTS & UI2C_PROTSTS_STORIF_Msk));
    UI2C0->PROTSTS = UI2C_PROTSTS_STORIF_Msk;
    UI2C_SET_CONTROL_REG(UI2C0, UI2C_CTL_PTRG);
    return n;
}

int main(void)
{
    static const uint8_t reset[] = {0xFE, 0x54, 0x00, 0x11, 0x22}, plain[] = {0x0C, 0x97, 0x1C};
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(USCI0_MODULE);
    SYS->GPB_MFPH = (SYS->GPB_MFPH & ~(SYS_GPB_MFPH_PB12MFP_Msk | SYS_GPB_MFPH_PB13MFP_Msk)) | SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPA_MFPH = (SYS->GPA_MFPH & ~(SYS_GPA_MFPH_PA10MFP_Msk | SYS_GPA_MFPH_PA11MFP_Msk)) | SYS_GPA_MFPH_PA11MFP_USCI0_CLK | SYS_GPA_MFPH_PA10MFP_USCI0_DAT0;
    SYS_LockReg();
    SystemCoreClockUpdate();
    UART_Open(UART0, 115200);
    UI2C_Open(UI2C0, 400000);
    int first = write(reset, sizeof reset), second = write(plain, sizeof plain);
    unsigned config = UI2C_ReadByteOneReg(UI2C0, GAUGE, 0x0C);   // the first byte of the register
    printf("reset %d of 5, config %d of 3, read %02x\n", first, second, config);
    while (1);
}
