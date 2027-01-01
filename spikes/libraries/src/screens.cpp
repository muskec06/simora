#include "lib.h"
#ifdef ARDUINO_ARCH_STM32   // the libraries of the one chip do not do for the other: GAPS in gen.py
#include <Adafruit_SPIFlash.h>
Adafruit_FlashTransport_SPI wires(P6, SPI);
Adafruit_SPIFlash flash(&wires);
#else
#include <Adafruit_ILI9341.h>
#include <Adafruit_ST7789.h>
Adafruit_ILI9341 ili(P0, P1, P2);
Adafruit_ST7789 st(P3, P4, P5);
#endif

void setup() {
  Serial.begin(115200);
  for (int p : {P0, P3, P6}) { pinMode(p, OUTPUT); digitalWrite(p, HIGH); }
#ifndef ARDUINO_ARCH_STM32
  ili.begin();
  ili.fillScreen(ILI9341_BLACK);
  ili.fillRect(20, 20, 40, 40, ILI9341_RED);
  head("ili9341"); Serial.println(" drawn");
  st.init(240, 240);
  st.fillScreen(ST77XX_BLACK);
  st.fillRect(20, 20, 40, 40, ST77XX_GREEN);
  head("st7789"); Serial.println(" drawn");
#else
  if (begun("w25q32", flash.begin())) {
    static uint8_t out[300], in[300];
    for (int i = 0; i < 300; i++) out[i] = i * 7;
    flash.eraseSector(1);
    flash.writeBuffer(4096 + 200, out, sizeof out);
    flash.waitUntilReady();
    flash.readBuffer(4096 + 200, in, sizeof in);
    head("w25q32"); Serial.print(' '); Serial.print(flash.getJEDECID(), HEX); value(sizeof in, 0); value(memcmp(in, out, sizeof in) != 0, 0); Serial.println();
  }
#endif
  Serial.println("LIB end");
}
void loop() {}
