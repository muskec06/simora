// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The M031's buses with the driver functions of Nuvoton's package: an SHT3x on I2C0 (PB4, PB5), a 24LC256 on I2C1 (PB0, PB1) and a W25Q32 on SPI0
// (PA0 to PA3) or QSPI0 (-DQUAD). With -DUSCI the two I2C buses are USCI0 (PA10, PA11) and USCI1 (PB2, PB1). Each -D below does one thing wrong; without one the line "bus ok" ends every round.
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

#ifdef USCI
#define AIR UI2C0
#define MEMORY UI2C1
#define AIR_MODULE USCI0_MODULE
#define MEMORY_MODULE USCI1_MODULE
#define call(name) UI2C_##name
#define SDA PA10
#define SCL PA11
#define SDA_LOW !(PA->PIN & BIT10)
#else
#define AIR I2C0
#define MEMORY I2C1
#define AIR_MODULE I2C0_MODULE
#define MEMORY_MODULE I2C1_MODULE
#define call(name) I2C_##name
#define SDA PB4
#define SCL PB5
#define SDA_LOW !(PB->PIN & BIT4)
#endif

static void i2c_pins(void)
{
#ifdef USCI
    SYS->GPA_MFPH = (SYS->GPA_MFPH & ~(SYS_GPA_MFPH_PA10MFP_Msk | SYS_GPA_MFPH_PA11MFP_Msk)) | SYS_GPA_MFPH_PA11MFP_USCI0_CLK
#ifndef NO_SDA
        | SYS_GPA_MFPH_PA10MFP_USCI0_DAT0
#endif
        ;
#else
    SYS->GPB_MFPL = (SYS->GPB_MFPL & ~(SYS_GPB_MFPL_PB4MFP_Msk | SYS_GPB_MFPL_PB5MFP_Msk)) | SYS_GPB_MFPL_PB5MFP_I2C0_SCL
#ifndef NO_SDA
        | SYS_GPB_MFPL_PB4MFP_I2C0_SDA
#endif
        ;
#endif
}

#ifdef USCI
// What the unit itself says about a held bus: no START within its time-out of 1024 x 32 clocks.
static void ask_unit(void)
{
    UI2C_EnableTimeout(UI2C0, 1023);
    UI2C_EnableInt(UI2C0, UI2C_TO_INT_MASK);
    UI2C_START(UI2C0);
    TIMER_Open(TIMER0, TIMER_CONTINUOUS_MODE, 1000000);
    TIMER_SET_PRESCALE_VALUE(TIMER0, 47);
    TIMER_SET_CMP_VALUE(TIMER0, 0xFFFFFF);
    TIMER_Start(TIMER0);
    while (!UI2C_GET_TIMEOUT_FLAG(UI2C0) && !UI2C_GetIntFlag(UI2C0, UI2C_STAR_INT_MASK) && TIMER_GetCounter(TIMER0) < 5000);
    printf("start %d, time-out %d after %lu us\n", UI2C_GetIntFlag(UI2C0, UI2C_STAR_INT_MASK) != 0, (int)UI2C_GET_TIMEOUT_FLAG(UI2C0), (unsigned long)TIMER_GetCounter(TIMER0));
    TIMER_Close(TIMER0);
    UI2C_DisableInt(UI2C0, UI2C_TO_INT_MASK);
    UI2C_DisableTimeout(UI2C0);
    UI2C_ClearTimeoutFlag(UI2C0);
    UI2C_SET_CONTROL_REG(UI2C0, 0);
}
#endif

// A part that holds SDA low is waiting for clocks: nine of them, by hand (UM10204, 3.1.16).
static void free_bus(void)
{
#ifdef USCI
    SYS->GPA_MFPH &= ~(SYS_GPA_MFPH_PA10MFP_Msk | SYS_GPA_MFPH_PA11MFP_Msk);
    GPIO_SetMode(PA, BIT10 | BIT11, GPIO_MODE_OPEN_DRAIN);
#else
    SYS->GPB_MFPL &= ~(SYS_GPB_MFPL_PB4MFP_Msk | SYS_GPB_MFPL_PB5MFP_Msk);
    GPIO_SetMode(PB, BIT4 | BIT5, GPIO_MODE_OPEN_DRAIN);
#endif
    SDA = 1;
    for (int n = 0; n < 9; n++) {
        SCL = 0;
        CLK_SysTickDelay(5);
        SCL = 1;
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
    CLK_EnableModuleClock(AIR_MODULE);
#endif
    CLK_EnableModuleClock(MEMORY_MODULE);
    CLK_EnableModuleClock(FLASH_MODULE);
    SYS->GPB_MFPH = (SYS->GPB_MFPH & ~(SYS_GPB_MFPH_PB12MFP_Msk | SYS_GPB_MFPH_PB13MFP_Msk)) | SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
#ifdef USCI
    CLK_EnableModuleClock(TMR0_MODULE);
    CLK_SetModuleClock(TMR0_MODULE, CLK_CLKSEL1_TMR0SEL_HIRC, 0);
    SYS->GPB_MFPL |= SYS_GPB_MFPL_PB2MFP_USCI1_DAT0 | SYS_GPB_MFPL_PB1MFP_USCI1_CLK;
#else
    SYS->GPB_MFPL |= SYS_GPB_MFPL_PB0MFP_I2C1_SDA | SYS_GPB_MFPL_PB1MFP_I2C1_SCL;
#endif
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
    call(Open)(AIR, I2C_HZ);
    call(Open)(MEMORY, 400000);
#ifdef WIDTH16
    UI2C0->LINECTL = 0;
#endif
#ifdef QUAD
    QSPI_Open(QSPI0, QSPI_MASTER, QSPI_MODE_0, 8, SPI_HZ);
    QSPI_DisableAutoSS(QSPI0);
#else
    SPI_Open(SPI0, SPI_MASTER, FLASH_MODE, 8, SPI_HZ);
    SPI_DisableAutoSS(SPI0);
#endif
    printf("i2c %lu Hz\n", (unsigned long)call(GetBusClockFreq)(AIR));

    for (unsigned round = 1;; round++) {
        uint8_t raw[6] = {0}, cmd[2] = {0x24, 0x00};
        int ok = 1;
        if (SDA_LOW) {
            printf("SDA is low\n");
#ifdef USCI
            ask_unit();
#endif
#ifndef NO_RECOVERY
            free_bus();
#endif
        }
        if (!SDA_LOW && call(WriteMultiBytes)(AIR, 0x44, cmd, 2) == 2) {
            CLK_SysTickDelay(16000);
            if (call(ReadMultiBytes)(AIR, 0x44, raw, 6) == 6)
                printf("t %ld\n", (long)(-4500 + 17500L * ((raw[0] << 8) | raw[1]) / 65535));
            else ok = 0;
        } else ok = 0;
        if (!ok) printf("sht3x: no answer\n");

        uint8_t back = 0;
        call(WriteByteTwoRegs)(MEMORY, 0x50, (uint16_t)(0x100 + round), (uint8_t)(round * 7));
        CLK_SysTickDelay(5500);
        back = call(ReadByteTwoRegs)(MEMORY, 0x50, (uint16_t)(0x100 + round));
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
