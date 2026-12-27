// The app of spikes/own as an Arduino sketch for the nRF52840 DK: the core's pins 11 and 13 are the chip's P0.23 and P0.25.
#include <Arduino.h>
unsigned long last; int n, presses, was = HIGH;
void setup() { Serial.begin(115200); pinMode(11, INPUT_PULLUP); pinMode(13, OUTPUT); Serial.println("START 1"); last = millis(); }
void loop() {
  if (millis() - last >= 500) { last += 500; Serial.print("TICK "); Serial.println(++n); }
  int now = digitalRead(11);
  if (was == HIGH && now == LOW) { digitalWrite(13, ++presses & 1); Serial.print("PRESSED "); Serial.println(presses); }
  was = now; delay(10);
}
