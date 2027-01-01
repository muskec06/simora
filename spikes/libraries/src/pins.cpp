#include "lib.h"
#include <DHT.h>
#include <DallasTemperature.h>
#include <HCSR04.h>
#include <HX711.h>
#include <max6675.h>

DHT d22(P0, DHT22), d11(P6, DHT11);
OneWire wire(P2);
DallasTemperature probes(&wire);
HX711 scale;
UltraSonicDistanceSensor sonar(P5, P1);   // the echo on a pin below 8: pulseIn() of STM32duino loses the others
MAX6675 tc(P8, P10, P9);

void setup() {
  Serial.begin(115200);
  d22.begin();
  d11.begin();
  delay(1000);
  head("dht22"); value(d22.readTemperature()); value(d22.readHumidity()); Serial.println();
  head("dht11"); value(d11.readTemperature()); value(d11.readHumidity()); Serial.println();
  probes.begin();
  probes.requestTemperatures();
  head("ds18b20"); value(probes.getDeviceCount(), 0); value(probes.getTempCByIndex(0), 2); Serial.println();
  scale.begin(P4, P3);
  head("hx711"); value(scale.read_average(3), 0); Serial.println();
  head("hcsr04"); value(sonar.measureDistanceCm()); Serial.println();
  head("max6675-pins"); value(tc.readCelsius(), 2); Serial.println();
  Serial.println("LIB end");
}
void loop() {}
