// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// A setting that has to live through a power cut, in the last two pages of the M031's flash. UART0 (PB12, PB13): '+' adds one to the value and saves it; a line that ends
// with '\n' is counted. The new value goes to the older page and counts only with its checksum, so one good page is always there.
// Each -D does one thing wrong: ONE_PAGE erases the only copy before it writes, NO_ENABLE forgets APUEN, NO_ERASE writes over the old value.
#include <stdio.h>
#include "NuMicro.h"

#ifndef FLASH_END
#define FLASH_END 0x4000UL      // 16 KB, the smallest part
#endif
#define PAGE(n) (FLASH_END - 0x400UL + 0x200UL * (n))

struct entry { uint32_t number, value, check; };

static uint32_t checksum(uint32_t number, uint32_t value)
{
    CRC_Open(CRC_32, 0, 0xFFFFFFFF, CRC_WDATA_32);
    CRC_WRITE_DATA(number);
    CRC_WRITE_DATA(value);
    return CRC_GetChecksum();
}

static int good(struct entry *e, int page)
{
    uint32_t *w = (uint32_t *)e;
    for (int i = 0; i < 3; i++)
        w[i] = FMC_Read(PAGE(page) + 4 * i);
    return e->number != 0xFFFFFFFF && e->check == checksum(e->number, e->value);
}

static int newest(struct entry *e)           // the page that holds, -1: none
{
    struct entry a, b;
    int ga = good(&a, 0), gb = good(&b, 1);
    if (!ga && !gb)
        return -1;
    int page = gb && (!ga || b.number > a.number);
    *e = page ? b : a;
    return page;
}

static int save(uint32_t value)
{
    struct entry e;
    int page = newest(&e);
    uint32_t w[3] = {page < 0 ? 1 : e.number + 1, value, 0};
    w[2] = checksum(w[0], w[1]);
#ifdef ONE_PAGE
    page = 0;
#else
    page = page < 0 ? 0 : !page;
#endif
#ifndef NO_ENABLE
    FMC_ENABLE_AP_UPDATE();
#endif
#ifndef NO_ERASE
    if (FMC_Erase(PAGE(page)) != 0)
        return -1;
#endif
    for (int i = 0; i < 3; i++)
        if (FMC_Write(PAGE(page) + 4 * i, w[i]) != 0)
            return -1;
    FMC_DISABLE_AP_UPDATE();
    return page;
}

int main(void)
{
    SYS_UnlockReg();
    CLK_EnableModuleClock(UART0_MODULE);
    CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
    CLK_EnableModuleClock(CRC_MODULE);
    SystemCoreClockUpdate();
    SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD;
    UART_Open(UART0, 115200);
    setvbuf(stdout, NULL, _IONBF, 0);        // newlib would take 1 KB of the 2 KB for its line buffer, and the stack runs into it
    FMC_Open();                              // the registers stay unlocked: every FMC command needs it

    struct entry e = {0, 20, 0};
    int page = newest(&e);
    if (page < 0)
        printf("value %lu, the default\n", (unsigned long)e.value);
    else
        printf("value %lu from page %d\n", (unsigned long)e.value, page);

    for (unsigned heard = 0;;) {
        if (!UART_GET_RX_EMPTY(UART0)) {
            int c = UART_READ(UART0);
            if (c == '+') {
                e.value++;
                page = save(e.value);
                if (page < 0)
                    printf("not saved\n");
                else
                    printf("saved %lu in page %d\n", (unsigned long)e.value, page);
            } else if (c == '\n') {
                printf("heard %u\n", heard);
                heard = 0;
            } else {
                heard++;
            }
        }
    }
}
