#include "lib.h"
#include <ADS1220_WE.h>
#include <Adafruit_LIS3DH.h>
#include <Adafruit_MAX31855.h>
#include <Adafruit_MAX31865.h>
#include <Adafruit_MCP23X17.h>
#include <Adafruit_MCP3008.h>
#include <MAX6675.h>

Adafruit_MAX31855 tc(P0);
MAX6675 kt(P1, &SPI);
Adafruit_MAX31865 rtd(P2);
Adafruit_MCP3008 adc;
ADS1220_WE fine(P4, P5);
Adafruit_LIS3DH lis(P6);
Adafruit_MCP23X17 port;

void setup() {
  Serial.begin(115200);
  for (int p : {P0, P1, P2, P3, P4, P6, P7}) { pinMode(p, OUTPUT); digitalWrite(p, HIGH); }   // several parts on one bus: none may listen in
  SPI.begin();
  if (begun("max31855", tc.begin())) {
    delay(500);
    head("max31855"); value(tc.readCelsius(), 2); value(tc.readInternal(), 2); Serial.println();
  }
  kt.begin();
  delay(250);
  if (begun("max6675", kt.read() == STATUS_OK)) { head("max6675"); value(kt.getCelsius(), 2); Serial.println(); }
  if (begun("max31865", rtd.begin(MAX31865_3WIRE))) { head("max31865"); value(rtd.temperature(100, 430)); Serial.println(); }
  if (begun("mcp3008", adc.begin(P3))) {
    head("mcp3008"); value(adc.readADC(0), 0); value(adc.readADC(7), 0); value(adc.readADCDifference(7), 0); Serial.println();
  }
  if (begun("ads1220", fine.init())) {
    fine.bypassPGA(true);
    fine.setCompareChannels(ADS1220_MUX_0_AVSS);
    float single = fine.getVoltage_mV();
    fine.bypassPGA(false);
    fine.setCompareChannels(ADS1220_MUX_0_1);
    fine.setGain(ADS1220_GAIN_128);
    head("ads1220"); value(single); value(fine.getVoltage_mV(), 3); Serial.println();
  }
  if (begun("lis3dh-spi", lis.begin())) {
    sensors_event_t a;
    lis.setRange(LIS3DH_RANGE_4_G);
    delay(20);
    lis.getEvent(&a);
    head("lis3dh-spi"); value(a.acceleration.x); value(a.acceleration.z); Serial.println();
  }
  if (begun("mcp23s17", port.begin_SPI(P7))) {
    port.pinMode(0, OUTPUT);
    port.digitalWrite(0, HIGH);
    port.pinMode(8, INPUT);
    port.pinMode(9, INPUT);
    head("mcp23s17"); value(port.digitalRead(8), 0); value(port.digitalRead(9), 0); Serial.println();
  }
  Serial.println("LIB end");
}
void loop() {}
