// Simora S3-04b step 3: every simple GPIO part on the ESP32-C3. LED blinks on GPIO2; a PIR on GPIO1 switches
// a relay on GPIO10; the BOOT button (GPIO9) sounds a 2 kHz buzzer on GPIO6; a pot on GPIO0 turns an SG90
// servo on GPIO7 (1..2 ms at 50 Hz); an LDR divider on GPIO3 is logged.
// Build: python -m simora build spikes/gpio-parts -e esp32c3 --base --out spikes/gpio-parts/.pio/build/esp32c3
#include <verino.h>

namespace {
vr::Pin led{2, vr::Output};
vr::Pin pir{1, vr::Input};
vr::Pin relay{10, vr::Output};
vr::Pin button{9, vr::InputPullup};
vr::Pwm buzzer{6, 2000};
vr::Pwm servo{7, 50};
vr::AnalogIn pot{0};
vr::AnalogIn ldr{3};
}  // namespace

VR_APP() {
  vr::Every blink{500}, report{1000};
  bool beeping = false;
  for (;;) {
    if (blink) led.toggle();
    relay.write(pir.read());
    bool pressed = !button.read();
    if (pressed != beeping) { beeping = pressed; buzzer.set_duty_permille(pressed ? 500 : 0); }
    if (auto mv = pot.read_mv()) servo.set_duty_permille(uint16_t(50 + *mv * 50 / 3300));   // 1..2 ms of 20 ms
    if (report) {
      auto p = pot.read_mv(), l = ldr.read_mv();
      vr::log::info("pot %u mV  ldr %u mV  pir %d  button %d", p ? *p : 0, l ? *l : 0, pir.read(), pressed);
    }
    vr::delay_ms(20);
  }
}
