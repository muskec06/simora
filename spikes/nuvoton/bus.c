// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The M031's buses with the driver functions of Nuvoton's package: an SHT3x on I2C0 (PB4, PB5), a 24LC256 on I2C1 (PB0, PB1) and a W25Q32 on SPI0
// (PA0 to PA3) or QSPI0 (-DQUAD). Each -D below does one thing wrong; without one the line "bus ok" ends every round.
#include <stdio.h>
#include "NuMicro.h"

#ifdef QUAD
#define FLASH QSPI0
#define FLASH_MODULE QSPI0_MODULE
#define FLASH_PINS (SYS_GPA_MFPL_PA0MFP_QSPI0_MOSI0 | SYS_GPA_MFPL_PA1MFP_QSPI0_MISO0 | SYS_GPA_MFPL_PA2MFP_QSPI0_CLK)
#define FLASH_SS SYS_GPA_MFPL_PA3MFP_QSPI0_SS
#else
#define FLASH SPI0
#define FLASH_MODULE SPI0_MODULE
#define FLASH_PINS (SYS_GPA_MFPL_PA0MFP_SPI0_MOSI | SYS_GPA_MFPL_PA1MFP_SPI0_MISO | SYS_GPA_MFPL_PA2MFP_SPI0_CLK)
#define FLASH_SS SYS_GPA_MFPL_PA3MFP_SPI0_SS
#endif
#ifndef I2C_HZ
#define I2C_HZ 400000
#endif
#ifndef FLASH_MODE
#define FLASH_MODE SPI_MODE_0
#endif
#ifndef SPI_HZ
#define SPI_HZ 12000000
#endif

static void i2c_pins(void)
{
    SYS->GPB_MFPL = (SYS->GPB_MFPL & ~(SYS_GPB_MFPL_PB4MFP_Msk | SYS_GPB_MFPL_PB5MFP_Msk)) | SYS_GPB_MFPL_PB5MFP_I2C0_SCL
#ifndef NO_SDA
        | SYS_GPB_MFPL_PB4MFP_I2C0_SDA
#endif
        ;
}

// A part that holds SDA low is waiting for clocks: nine of them, by hand (UM10204, 3.1.16).
static void free_bus(void)
{
    SYS->GPB_MFPL &= ~(SYS_GPB_MFPL_PB4MFP_Msk | SYS_GPB_MFPL_PB5MFP_Msk);
    GPIO_SetMode(PB, BIT4 | BIT5, GPIO_MODE_OPEN_DRAIN);
    PB4 = 1;
    for (int n = 0; n < 9; n++) {
        PB5 = 0;
        CLK_SysTickDelay(5);
        PB5 = 1;
        CLK_SysTickDelay(5);
    }
    i2c_pins();
}

static uint8_t flash(uint8_t out)
{
    while (FLASH->STATUS & SPI_STATUS_TXFULL_Msk);
    FLASH->TX = out;
    while (FLASH->STATUS & SPI_STATUS_RXEMPTY_Msk);
    return (uint8_t)FLASH->RX;
}

static void select(int on)
{
    while (FLASH->STATUS & SPI_STATUS_BUSY_Msk);
#ifdef GPIO_SS
    PA3 = !on;
#else
    FLASH->SSCTL = on ? 1 : 0;
#endif
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
#ifndef NO_CLOCK
    CLK_EnableModuleClock(I2C0_MODULE);
#endif
    CLK_EnableModuleClock(I2C1_MODULE);
    CLK_EnableModuleClock(FLASH_MODULE);
    SYS->GPB_MFPH = (SYS->GPB_MFPH & ~(SYS_GPB_MFPH_PB12MFP_Msk | SYS_GPB_MFPH_PB13MFP_Msk)) | SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    SYS->GPB_MFPL |= SYS_GPB_MFPL_PB0MFP_I2C1_SDA | SYS_GPB_MFPL_PB1MFP_I2C1_SCL;
    i2c_pins();
#ifdef GPIO_SS
    PA3 = 1;
    GPIO_SetMode(PA, BIT3, GPIO_MODE_OUTPUT);
    SYS->GPA_MFPL = FLASH_PINS;
#else
    SYS->GPA_MFPL = FLASH_PINS | FLASH_SS;
#endif
    SYS_LockReg();
    SystemCoreClockUpdate();
    UART_Open(UART0, 115200);
    I2C_Open(I2C0, I2C_HZ);
    I2C_Open(I2C1, 400000);
#ifdef QUAD
    QSPI_Open(QSPI0, QSPI_MASTER, QSPI_MODE_0, 8, SPI_HZ);
    QSPI_DisableAutoSS(QSPI0);
#else
    SPI_Open(SPI0, SPI_MASTER, FLASH_MODE, 8, SPI_HZ);
    SPI_DisableAutoSS(SPI0);
#endif
    printf("i2c %lu Hz\n", (unsigned long)I2C_GetBusClockFreq(I2C0));

    for (unsigned round = 1;; round++) {
        uint8_t raw[6] = {0}, cmd[2] = {0x24, 0x00};
        int ok = 1;
        if (!(PB->PIN & BIT4)) {
            printf("SDA is low\n");
#ifndef NO_RECOVERY
            free_bus();
#endif
        }
        if (PB->PIN & BIT4 && I2C_WriteMultiBytes(I2C0, 0x44, cmd, 2) == 2) {
            CLK_SysTickDelay(16000);
            if (I2C_ReadMultiBytes(I2C0, 0x44, raw, 6) == 6)
                printf("t %ld\n", (long)(-4500 + 17500L * ((raw[0] << 8) | raw[1]) / 65535));
            else ok = 0;
        } else ok = 0;
        if (!ok) printf("sht3x: no answer\n");

        uint8_t back = 0;
        I2C_WriteByteTwoRegs(I2C1, 0x50, (uint16_t)(0x100 + round), (uint8_t)(round * 7));
        CLK_SysTickDelay(5500);
        back = I2C_ReadByteTwoRegs(I2C1, 0x50, (uint16_t)(0x100 + round));
        if (back != (uint8_t)(round * 7)) { ok = 0; printf("eeprom: %02x\n", back); }

        select(1);
        flash(0x9F);
        unsigned id = flash(0xFF);
        id = id << 8 | flash(0xFF);
        id = id << 8 | flash(0xFF);
        select(0);
        printf("flash %06x\n", id);
        if (id != 0xEF4016) ok = 0;
        printf("bus %s\n", ok ? "ok" : "failed");
        CLK_SysTickDelay(100000);
        CLK_SysTickDelay(100000);
    }
}
