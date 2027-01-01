#include "lib.h"
#include <Adafruit_ADS1X15.h>
#include <Adafruit_AHTX0.h>
#include <Adafruit_BMP280.h>
#include <Adafruit_INA219.h>
#include <Adafruit_MAX1704X.h>
#include <Adafruit_SHT31.h>
#include <BH1750.h>
#include <INA226.h>
#include <MPU9250.h>
#include <SensirionI2cScd4x.h>

Adafruit_BMP280 bmp;
Adafruit_SHT31 sht31;
Adafruit_AHTX0 aht;
BH1750 light(0x23);
Adafruit_INA219 ina219(0x40);
INA226 ina226(0x41);
Adafruit_ADS1115 ads;
Adafruit_MAX17048 gauge;
SensirionI2cScd4x scd;
MPU9250 nine;

void setup() {
  Serial.begin(115200);
  Wire.begin();
  if (begun("bmp280", bmp.begin(0x77))) {
    head("bmp280"); value(bmp.readTemperature()); value(bmp.readPressure() / 100, 0); Serial.println();
  }
  if (begun("sht31", sht31.begin(0x44))) {
    float t, h;
    sht31.readBoth(&t, &h);
    head("sht31"); value(t); value(h); Serial.println();
  }
  if (begun("aht20", aht.begin())) {
    sensors_event_t h, t;
    aht.getEvent(&h, &t);
    head("aht20"); value(t.temperature); value(h.relative_humidity); Serial.println();
  }
  if (begun("bh1750", light.begin(BH1750::ONE_TIME_HIGH_RES_MODE))) {
    while (!light.measurementReady(true)) delay(1);
    head("bh1750"); value(light.readLightLevel(), 0); Serial.println();
  }
  if (begun("ina219", ina219.begin())) {
    head("ina219"); value(ina219.getBusVoltage_V(), 2); value(ina219.getShuntVoltage_mV(), 2); value(ina219.getCurrent_mA()); Serial.println();
  }
  if (begun("ina226", ina226.begin())) {
    const int wrong = ina226.setMaxCurrentShunt(1, 0.05);
    ina226.waitConversionReady();
    head("ina226"); Serial.print(wrong ? " wrong" : ""); value(ina226.getBusVoltage(), 2); value(ina226.getShuntVoltage_mV(), 2); value(ina226.getCurrent_mA()); Serial.println();
  }
  if (begun("ads1115", ads.begin(0x48))) {
    ads.setGain(GAIN_ONE);
    head("ads1115"); value(ads.computeVolts(ads.readADC_SingleEnded(0)), 3); value(ads.computeVolts(ads.readADC_SingleEnded(3)), 3);
    value(ads.computeVolts(ads.readADC_Differential_0_1()), 3); Serial.println();
  }
  if (begun("max17048", gauge.begin())) {
    delay(1100);   // the first state of charge comes after a second
    head("max17048"); value(gauge.cellVoltage(), 2); value(gauge.cellPercent(), 0); Serial.println();
  }
  nine.verbose(true);
  if (begun("mpu9250", nine.setup(0x68))) {
    delay(30);
    for (int i = 0; i < 20 && !nine.update(); i++) delay(1);
    head("mpu9250"); value(nine.getAccX(), 2); value(nine.getAccZ(), 2); value(nine.getGyroY(), 0); value(nine.getMagX(), 0); value(nine.getMagZ(), 0); Serial.println();
  }
  scd.begin(Wire, 0x62);
  scd.wakeUp();   // not acknowledged, as the data sheet says
  scd.stopPeriodicMeasurement();
  if (begun("scd4x-sensirion", !scd.startPeriodicMeasurement())) {
    bool ready = false;
    for (int i = 0; i < 70 && !ready; i++) { delay(100); scd.getDataReadyStatus(ready); }
    uint16_t co2 = 0;
    float t = 0, h = 0;
    scd.readMeasurement(co2, t, h);
    head("scd4x-sensirion"); value(co2, 0); value(t); value(h); Serial.println();
  }
  Serial.println("LIB end");
}
void loop() {}
