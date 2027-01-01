// Simora phase 45/04: Serial is a CDC port on the chip's USB OTG unit (STM32duino). The LED blinks once a second, a line comes with it, and what is typed comes back. WAITS begins only when a
// computer listens, as many examples do: on a charger the board never starts.
#include <Arduino.h>

constexpr int LED = PB0;

void setup() {
  pinMode(LED, OUTPUT);
  Serial.begin(115200);
#ifdef WAITS
  while (!Serial) delay(10);
#endif
  Serial.println("USB start");
}

void loop() {
  static uint32_t next = 0, beat = 0;
  static String line;
  while (Serial.available()) {
    const char c = Serial.read();
    if (c != '\n') {
      line += c;
      continue;
    }
    Serial.printf("heard '%s'\n", line.c_str());
    line = "";
  }
  if (millis() >= next) {
    next += 500;
    digitalWrite(LED, beat & 1);
    Serial.printf("BEAT %u\n", (unsigned)beat++);
  }
  delay(1);
}
