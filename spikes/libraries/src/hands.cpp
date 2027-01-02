#include "lib.h"
#include <Bounce2.h>
#ifndef ARDUINO_ARCH_STM32   // gen.py GAPS
#include <Encoder.h>
#endif

Bounce2::Button button;

void setup() {
  Serial.begin(115200);
  button.attach(P0, INPUT_PULLUP);
  button.interval(20);
  button.setPressedState(LOW);
  delay(50);
  Serial.println("ready");
  int down = 0, up = 0;
  for (uint32_t t = millis(); millis() - t < 4000 && !up; delay(1)) {
    button.update();
    if (button.pressed()) { down++; Serial.println("down"); }
    if (button.released()) up++;
  }
  head("bounce2"); value(down, 0); value(up, 0); Serial.println();
#ifndef ARDUINO_ARCH_STM32
  Encoder knob(P1, P2);
  Serial.println("turn");
  long was = 0;
  for (uint32_t t = millis(); millis() - t < 4000 && labs(was) < 4;) {
    long at = labs(knob.read());
    if (at != was) { was = at; Serial.print("at "); Serial.println(at); }
  }
  head("encoder"); value(was, 0); Serial.println();
#endif
  Serial.println("LIB end");
}
void loop() {}
