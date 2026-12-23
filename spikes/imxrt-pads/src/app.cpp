// i.MX RT1064 pads: A0 (GPIO1_IO26, ADC1 channel 15), A5 (GPIO1_IO16, ADC1 channel 5) and GPIO1_IO30 (ADC2 channel 3)
// printed as raw counts; a servo-rate PWM on D5 (GPIO1_IO10) and D2 (GPIO1_IO11), the two outputs of one FlexPWM submodule.
#include <verino.h>

vr::AnalogIn a0{26}, a5{16}, b{30};
vr::Pwm x{10, 50}, y{11, 50};

VR_APP() {
  x.set_duty_permille(75);
  y.set_duty_permille(500);
  for (;;) {
    vr::log::info("ADC %u %u %u", unsigned(a0.read_raw().value_or(9999)), unsigned(a5.read_raw().value_or(9999)),
                  unsigned(b.read_raw().value_or(9999)));
    vr::delay_ms(200);
  }
}
