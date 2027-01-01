#include "lib.h"
#include <TFT_eSPI.h>

TFT_eSPI tft;

void setup() {
  Serial.begin(115200);
  tft.init();
  tft.fillScreen(TFT_BLACK);
  tft.fillRect(20, 20, 40, 40, TFT_BLUE);
  head("tft-espi"); Serial.println(" drawn");
  Serial.println("LIB end");
}
void loop() {}
