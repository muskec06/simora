/* Spike: the smallest i.MX RT1064 program Simora can run in Renode (RAM-linked, no SDK drivers): SysTick
 * ticks every millisecond and LPUART1 prints one line per second. Register access only, through the
 * MCUXpresso SDK device header (BSD-3-Clause). */
#include "MIMXRT1064.h"

static volatile uint32_t ms;

void SysTick_Handler(void) { ++ms; }

static void put(char c)
{
    while (!(LPUART1->STAT & LPUART_STAT_TDRE_MASK)) {
    }
    LPUART1->DATA = (uint32_t)c;
}

static void puts_(const char *s)
{
    while (*s) {
        put(*s++);
    }
}

static void put_u(uint32_t v)
{
    char b[11];
    int n = 0;
    do {
        b[n++] = (char)('0' + v % 10);
        v /= 10;
    } while (v);
    while (n) {
        put(b[--n]);
    }
}

int main(void)
{
    LPUART1->CTRL = LPUART_CTRL_TE_MASK | LPUART_CTRL_RE_MASK;
    SysTick->LOAD = 72000000u / 1000u - 1u;   /* Renode's i.MX RT platform fixes SysTick at 72 MHz */
    SysTick->VAL = 0;
    SysTick->CTRL = SysTick_CTRL_CLKSOURCE_Msk | SysTick_CTRL_TICKINT_Msk | SysTick_CTRL_ENABLE_Msk;
    puts_("imxrt1064 up\r\n");
    uint32_t last = 0, n = 0;
    for (;;) {
        if (ms - last >= 1000u) {
            last += 1000u;
            puts_("tick ");
            put_u(++n);
            puts_("\r\n");
        }
    }
}
