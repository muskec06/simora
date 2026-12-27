// The same without STM32Cube calls: the Arduino core sets the clock its variant says.
#include <Arduino.h>

void setup() {
    Serial.begin(115200);
    Serial.println("START 1");
}

void loop() {
    static unsigned n = 0;
    delay(500);
    Serial.print("TICK ");
    Serial.println(++n);
}
