#include "lib.h"
#include <Adafruit_VL53L0X.h>
#include <MPU6050.h>

MPU6050 six(0x69);
Adafruit_VL53L0X tof;

void setup() {
  Serial.begin(115200);
  Wire.begin();
  six.initialize();
  if (begun("mpu6050-i2cdevlib", six.testConnection())) {
    int16_t ax, ay, az, gx, gy, gz;
    delay(20);
    six.getMotion6(&ax, &ay, &az, &gx, &gy, &gz);
    head("mpu6050-i2cdevlib"); value(ax / 16384.0, 2); value(az / 16384.0, 2); value(gy / 131.0, 0); value(six.getTemperature() / 340.0 + 36.53, 0); Serial.println();
  }
  if (begun("vl53l0x-adafruit", tof.begin(0x29))) {
    VL53L0X_RangingMeasurementData_t m;
    tof.rangingTest(&m, false);
    head("vl53l0x-adafruit"); value(m.RangeMilliMeter, 0); value(m.RangeStatus, 0); Serial.println();
  }
  Serial.println("LIB end");
}
void loop() {}
