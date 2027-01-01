#include "lib.h"
#include <RadioLib.h>

SX1262 radio = new Module(P0, P2, RADIOLIB_NC, P1);

void setup() {
  Serial.begin(115200);
  ConfigLoRa_t set;
  set.frequency = 868100000;
  set.bandwidth = 125000;
  set.spreadingFactor = 7;
  if (begun("sx1262", radio.begin(set) == RADIOLIB_ERR_NONE)) {
    int sent = radio.transmit("hello");
    Serial.println("listening");
    String got;
    int state = radio.receive(got);
    head("sx1262"); value(sent, 0); Serial.print(' ');
    if (state == RADIOLIB_ERR_NONE) { Serial.print(got); value(radio.getRSSI(), 0); value(radio.getSNR(), 2); Serial.println(); }
    else Serial.println(state);
  }
  Serial.println("LIB end");
}
void loop() {}
