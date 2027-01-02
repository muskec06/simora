// vr::Pwm::set_hz on STM32F4: PB10 (TIM2 CH3) at 1 kHz 25 %, PA1 (TIM2 CH2) 75 % on the same timer; after 1 s
// both move to 440 Hz with their duties kept, after 2 s PB10 plays a 50 % tone at 2 kHz.
// ESP32-S3 (LEDC, one timer for both channels) and ESP32: GPIO5 and GPIO6 instead of PB10 and PA1.
#include <verino.h>

#if defined(ESP_PLATFORM)
vr::Pwm a{5, 1000}, b{6, 1000};
#elif defined(VR_BACKEND_NRF52)
vr::Pwm a{32 + 1, 1000}, b{32 + 2, 1000};   // P1.01, P1.02
#elif defined(VR_BACKEND_NUMICRO)
vr::Pwm a{30, 1000}, b{31, 1000};   // PB14, PB15: PWM1 channels 1 and 0, one counter
#elif defined(VR_BACKEND_SAMD21)   // the last one begins first: PA9 and PA8 take TCC0, and PA5, which reaches nothing else, moves both to TCC1
vr::Pwm servo{5, 50}, a{8, 1000}, b{9, 1000};
#else
vr::Pwm a{1 * 16 + 10, 1000}, b{0 * 16 + 1, 1000};
#endif

VR_APP() {
  a.set_duty_permille(250);
  b.set_duty_permille(750);
#if defined(VR_BACKEND_SAMD21)
  servo.set_duty_permille(75);
#endif
  vr::log::info("PWM 1000 Hz");
  vr::delay_ms(1000);
  if (a.set_hz(440) != vr::Err::Ok) vr::log::fatal("PWM set_hz failed");
  vr::log::info("PWM %u Hz", unsigned(a.hz()));
  vr::delay_ms(1000);
  a.set_hz(2000);
  a.set_duty_permille(500);
  vr::log::info("PWM tone %u Hz", unsigned(a.hz()));
  for (;;) vr::delay_ms(1000);
}
