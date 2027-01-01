#include "lib.h"
#include <FastLED.h>

CRGB strip[3] = {CRGB::Red, CRGB(0, 255, 0), CRGB::Blue};

void setup() {
  Serial.begin(115200);
  FastLED.addLeds<WS2812, P3, GRB>(strip, 3);
  FastLED.show();
  head("fastled"); Serial.println(" shown");
  Serial.println("LIB end");
}
void loop() {}
