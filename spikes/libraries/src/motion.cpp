#include "lib.h"
#include <Adafruit_LIS3DH.h>
#include <Adafruit_LSM6DSOX.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_SHT4x.h>
#include <RTClib.h>
#include <SparkFun_SCD4x_Arduino_Library.h>
#include <VL53L0X.h>

Adafruit_MPU6050 mpu;
Adafruit_LIS3DH lis;
Adafruit_LSM6DSOX lsm;
Adafruit_SHT4x sht4;
RTC_DS3231 rtc;
SCD4x scd;
VL53L0X tof;

void setup() {
  Serial.begin(115200);
  Wire.begin();
  sensors_event_t a, g, t;
  if (begun("mpu6050-adafruit", mpu.begin(0x69))) {
    mpu.setAccelerometerRange(MPU6050_RANGE_4_G);
    mpu.setGyroRange(MPU6050_RANGE_500_DEG);
    delay(100);
    mpu.getEvent(&a, &g, &t);
    head("mpu6050-adafruit"); value(a.acceleration.x); value(a.acceleration.z); value(g.gyro.y * 57.29578f, 0); value(t.temperature, 0); Serial.println();
  }
  if (begun("lis3dh", lis.begin(0x18))) {
    lis.setRange(LIS3DH_RANGE_4_G);
    delay(10);
    lis.getEvent(&a);
    head("lis3dh"); value(a.acceleration.x); value(a.acceleration.z); Serial.println();
  }
  if (begun("lsm6dso", lsm.begin_I2C(0x6A))) {
    delay(20);
    lsm.getEvent(&a, &g, &t);
    head("lsm6dso"); value(a.acceleration.x); value(a.acceleration.z); value(g.gyro.y * 57.29578f, 0); Serial.println();
  }
  if (begun("sht4x", sht4.begin())) {
    sht4.getEvent(&g, &t);
    head("sht4x"); value(t.temperature); value(g.relative_humidity); Serial.println();
  }
  if (begun("ds3231", rtc.begin())) {
    const bool lost = rtc.lostPower();
    rtc.adjust(DateTime(2028, 2, 28, 23, 59, 58));
    delay(3100);
    char text[] = "YYYY-MM-DD hh:mm:ss";
    rtc.now().toString(text);
    head("ds3231"); Serial.print(lost ? " lost " : " kept "); Serial.print(text); value(rtc.getTemperature(), 2); Serial.println();
  }
  tof.setTimeout(500);
  if (begun("vl53l0x-pololu", tof.init())) {
    head("vl53l0x-pololu"); value(tof.readRangeSingleMillimeters(), 0);
    tof.startContinuous();
    tof.readRangeContinuousMillimeters();
    value(tof.readRangeContinuousMillimeters(), 0); Serial.println(tof.timeoutOccurred() ? " time-out" : "");
  }
  if (begun("scd4x-sparkfun", scd.begin())) {
    for (int i = 0; i < 70 && !scd.readMeasurement(); i++) delay(100);
    head("scd4x-sparkfun"); value(scd.getCO2(), 0); value(scd.getTemperature()); value(scd.getHumidity()); Serial.println();
  }
  Serial.println("LIB end");
}
void loop() {}
