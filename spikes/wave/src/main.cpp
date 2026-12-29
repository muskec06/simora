// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// A flow meter: an interrupt at every edge of WAVE; the edges of half a second and the width of the last pulse.
#include <Arduino.h>

static volatile uint32_t rises, rose, width;

static void edge() {
  uint32_t now = micros();
  if (digitalRead(WAVE)) {
    rises++;
    rose = now;
  } else {
    width = now - rose;
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(WAVE, INPUT);
  attachInterrupt(digitalPinToInterrupt(WAVE), edge, CHANGE);
}

void loop() {
  uint32_t before = rises, start = millis();
  while (millis() - start < 500) {
  }
  Serial.print("rises ");
  Serial.print(rises - before);
  Serial.print(" width ");
  Serial.println(width);
}
