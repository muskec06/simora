#include "lib.h"
#include <Adafruit_GPS.h>

#ifdef ARDUINO_ARCH_STM32
Uart line(PA3, PA2);
#else
HardwareSerial &line = Serial1;
#endif
Adafruit_GPS gps(&line);

void setup() {
  Serial.begin(115200);
#ifndef ARDUINO_ARCH_STM32
  line.begin(9600, SERIAL_8N1, P0, P1);
#endif
  gps.begin(9600);
  gps.sendCommand(PMTK_SET_NMEA_OUTPUT_RMCGGA);
  gps.sendCommand(PMTK_SET_NMEA_UPDATE_1HZ);
  bool rmc = false;
  for (uint32_t t = millis(); millis() - t < 9000 && !(rmc && gps.fix && gps.satellites);) {
    gps.read();
    if (gps.newNMEAreceived() && gps.parse(gps.lastNMEA())) rmc = rmc || gps.latitude_fixed;
  }
  head("gps"); value(gps.fix, 0); value(gps.latitude_fixed / 1e7, 4); value(gps.longitude_fixed / 1e7, 4); value(gps.altitude, 0); value(gps.satellites, 0); Serial.println();
  Serial.println("LIB end");
}
void loop() {}
