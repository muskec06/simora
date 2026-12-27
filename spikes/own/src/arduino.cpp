// The app of spikes/own as an Arduino sketch: a tick every 500 ms, a button that turns a LED over, and at the second press a restart that a counter survives.
#include <Arduino.h>
#include <Preferences.h>

const int button = 4, led = 5;
int was = HIGH, presses = 0, n = 0;
unsigned long last = 0;

void setup() {
  Serial.begin(115200);
  pinMode(button, INPUT_PULLUP);
  pinMode(led, OUTPUT);
  Preferences prefs;
  prefs.begin("own");
  int starts = prefs.getInt("starts", 0) + 1;
  prefs.putInt("starts", starts);
  prefs.end();
  Serial.printf("START %d\n", starts);
  last = millis();
}

void loop() {
  if (millis() - last >= 500) {
    last += 500;
    Serial.printf("TICK %d\n", ++n);
  }
  int now = digitalRead(button);
  if (was == HIGH && now == LOW) {
    digitalWrite(led, ++presses & 1);
    Serial.printf("PRESSED %d\n", presses);
    Serial.flush();
    if (presses == 2) ESP.restart();
  }
  was = now;
  delay(20);
}
