// A wait of 100 ms on PB5 and a PWM of 1 kHz on PB10 (TIM2), as the clock setup of the firmware makes them. WRONG: the PLL multiplies by
// three quarters of what the code believes, as after a copied setup for another crystal; every time is a third longer then.
#include <verino.h>
#if defined(STM32H7)
#include <stm32h7xx.h>
#elif defined(STM32F7)
#include <stm32f7xx.h>
#else
#include <stm32f4xx.h>
#endif

namespace {
vr::Pin out{21, vr::Output};
vr::Pwm pwm{1 * 16 + 10, 1000};

#ifdef WRONG
void wrong() {
  const uint32_t sw = RCC->CFGR & 7u;
#if defined(STM32H7)
  const uint32_t on = RCC_CR_PLL1ON, ready = RCC_CR_PLL1RDY;
#else
  const uint32_t on = RCC_CR_PLLON, ready = RCC_CR_PLLRDY;
#endif
  RCC->CR |= RCC_CR_HSION;
  RCC->CFGR &= ~7u;   // from the HSI while the PLL changes
  while (RCC->CFGR & RCC_CFGR_SWS) {
  }
  RCC->CR &= ~on;
  while (RCC->CR & ready) {
  }
#if defined(STM32H7)
  const uint32_t n = (RCC->PLL1DIVR & 0x1FFu) + 1;
  RCC->PLL1DIVR = (RCC->PLL1DIVR & ~0x1FFu) | (n * 3 / 4 - 1);
#else
  const uint32_t n = RCC->PLLCFGR >> 6 & 0x1FFu;
  RCC->PLLCFGR = (RCC->PLLCFGR & ~(0x1FFu << 6)) | (n * 3 / 4) << 6;
#endif
  RCC->CR |= on;
  while (!(RCC->CR & ready)) {
  }
  RCC->CFGR |= sw;
}
#endif
}  // namespace

VR_APP() {
#ifdef WRONG
  wrong();
#endif
  pwm.set_duty_permille(500);
  vr::log::info("PLL ready");
  for (;;) {
    out.high();
    vr::delay_ms(100);
    out.low();
    vr::delay_ms(100);
  }
}
