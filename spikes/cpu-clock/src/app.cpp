// The same time of work at the full clock and at half of it: PB5 is high for 200 ms each time, when the CPU's speed follows its clock.
// MIPS and MIPS_HALF are the instructions per microsecond at both (platformio.ini). BROKEN does the whole work at half the clock, as somebody
// does who saves current and forgets the deadline.
#include <verino.h>
#if __has_include(<NuMicro.h>)
#include <NuMicro.h>
#elif __has_include(<samd21g18a.h>)
#include <samd21g18a.h>
#elif defined(STM32G0)
#include <stm32g0xx.h>
#elif defined(STM32L4)
#include <stm32l4xx.h>
#elif defined(STM32F1)
#include <stm32f1xx.h>
#else
#include <stm32f4xx.h>
#endif

namespace {
vr::Pin busy{21, vr::Output};   // PB5; PA21 on the SAM D21

void half(bool on) {   // AHB / 2; SysTick and the UARTs slow down with it
#if __has_include(<NuMicro.h>)
  CLK->CLKDIV0 = (CLK->CLKDIV0 & ~0xFu) | (on ? 1u : 0u);
#elif __has_include(<samd21g18a.h>)
  PM_REGS->PM_APBASEL = PM_REGS->PM_APBBSEL = PM_REGS->PM_APBCSEL = on;   // no bus faster than the CPU
  PM_REGS->PM_CPUSEL = on;
#elif defined(STM32G0)
  RCC->CFGR = (RCC->CFGR & ~(0xFu << 8)) | (on ? 8u << 8 : 0u);
#else
  RCC->CFGR = (RCC->CFGR & ~(0xFu << 4)) | (on ? 8u << 4 : 0u);
#endif
}

void work(uint32_t mips) {
  uint32_t n = mips * 100000u;   // 200 ms, two instructions each round
  busy.high();
  __asm__ volatile(".syntax unified\n1: subs %0, #1\n bne 1b" : "+l"(n) : : "cc");
  busy.low();
}
}  // namespace

VR_APP() {
  vr::log::info("CLOCK full");
  vr::delay_ms(50);   // the line leaves the UART
  work(MIPS);
  vr::log::info("CLOCK half");
  vr::delay_ms(50);
  half(true);
#ifdef BROKEN
  work(MIPS);
#else
  work(MIPS_HALF);
#endif
  half(false);
  vr::log::info("CLOCK done");
  for (;;) vr::delay_ms(1000);
}
