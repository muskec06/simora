// A LED, a button with an interrupt, one that is asked and the serial line of the programming port (SERCOM5).
#include <Arduino.h>

static volatile uint32_t presses;
static void pressed() { presses++; }

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(2, INPUT_PULLUP);
  pinMode(3, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(3), pressed, FALLING);
  Serial.println("START zero");
}

void loop() {
  static uint32_t blinked, told;
  static bool on;
  static int asked = HIGH;
  const uint32_t now = millis();
  if (now - blinked >= 250) {
    blinked += 250;
    digitalWrite(LED_BUILTIN, on = !on);
  }
  const int level = digitalRead(2);
  if (level != asked) {
    asked = level;
    Serial.println(level ? "D2 up" : "D2 down");
  }
  if (presses != told) {
    told = presses;
    Serial.print("IRQ ");
    Serial.println(told);
  }
  while (Serial.available()) {
    const int c = Serial.read();
    if (c == '\n') {
      Serial.print(" at ");
      Serial.println(now >= 1000 ? "late" : "early");
    } else {
      Serial.write(c >= 'a' && c <= 'z' ? c - 32 : c);
    }
  }
}
