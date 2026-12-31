// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// A pin that is high for 120 ms of every 400 ms, and a line at each change.
#include <Arduino.h>

void setup() {
    Serial.begin(115200);
    pinMode(WAVE, OUTPUT);
    digitalWrite(WAVE, LOW);
}

void loop() {
    digitalWrite(WAVE, HIGH);
    Serial.println("UP");
    delay(120);
    digitalWrite(WAVE, LOW);
    Serial.println("DOWN");
    delay(280);
}
