# Known libraries, unchanged

Written by `python3 checks/libraries.py` from runs of spikes/libraries: libraries of PlatformIO's registry as they are, in Arduino sketches without Verino, each
with the part it is for. "yes": the library reports what the scenario set (or the part holds what the library wrote), and with other inputs, or without the
part, it reports something else. Nothing here was compared with real hardware. The libraries are fetched for the build; none is part of Simora.

| Library | Version | Part | What it does | STM32F411 | ESP32-C3 |
| --- | --- | --- | --- | --- | --- |
| adafruit/Adafruit BMP280 Library | 3.0.0 | bmp280 | temperature and pressure | yes | yes |
| adafruit/Adafruit SHT31 Library | 2.2.2 | sht3x | temperature and humidity | yes | yes |
| adafruit/Adafruit AHTX0 | 2.0.6 | aht20 | temperature and humidity | yes | yes |
| claws/BH1750 | 1.3.0 | bh1750 | one measurement | yes | yes |
| adafruit/Adafruit INA219 | 1.2.3 | ina219 | voltage, shunt, current for its 0.1 ohm | yes | yes |
| robtillaart/INA226 | 0.6.6 | ina226 | voltage, shunt, current for 0.05 ohm | yes | yes |
| adafruit/Adafruit ADS1X15 | 2.6.2 | ads1115 | two single-ended, one differential | yes | yes |
| adafruit/Adafruit MAX1704X | 1.0.3 | max17048 | cell voltage and charge | no | no |
| hideakitai/MPU9250 | 0.4.8 | mpu9250 | acceleration, rotation, magnetic field | yes | yes |
| sensirion/Sensirion I2C SCD4x | 1.1.0 | scd4x | CO2, temperature, humidity; periodic mode | yes | yes |
| adafruit/Adafruit MPU6050 | 2.2.9 | mpu6050 | acceleration, rotation, temperature | yes | yes |
| adafruit/Adafruit LIS3DH | 1.3.0 | lis3dh | acceleration | yes | yes |
| adafruit/Adafruit LSM6DS | 4.7.4 | lsm6dso | acceleration and rotation (class `Adafruit_LSM6DSOX`) | yes | yes |
| adafruit/Adafruit SHT4x Library | 1.0.5 | sht4x | temperature and humidity | yes | yes |
| adafruit/RTClib | 2.1.4 | ds3231 | lost power, set, three seconds over the end of a 28 February, temperature | yes | yes |
| pololu/VL53L0X | 1.3.1 | vl53l0x | one range, then continuous | yes | yes |
| sparkfun/SparkFun SCD4x Arduino Library | 1.1.2 | scd4x | CO2, temperature, humidity; periodic mode | yes | yes |
| adafruit/Adafruit MCP23017 Arduino Library | 2.3.2 | mcp23017 | a pin set, two read | yes | yes |
| adafruit/Adafruit MCP23017 Arduino Library | 2.3.2 | mcp23008 | a pin set, two read | yes | yes |
| robtillaart/PCF8574 | 0.4.6 | pcf8574 | the port written, two pins read | yes | yes |
| robtillaart/TCA9555 | 0.4.4 | tca9555 | a pin set, two read | yes | yes |
| robtillaart/TCA9548 | 0.3.2 | tca9548a | a part behind one of its channels | yes | yes |
| adafruit/Adafruit MCP4725 | 2.0.2 | mcp4725 | half of the scale | yes | yes |
| adafruit/Adafruit PWM Servo Driver Library | 3.0.3 | pca9685 | 50 Hz, a servo in the middle | yes | yes |
| robtillaart/I2C_EEPROM | 1.9.4 | eeprom_24lc256 | 100 bytes over two page ends, read back | yes | yes |
| adafruit/Adafruit FRAM I2C | 2.0.3 | mb85rc256v | 16 bytes at the end, read back | yes | no |
| mathertel/LiquidCrystal_PCF8574 | 2.3.0 | lcd1602 | two lines of text | yes | yes |
| olikraus/U8g2 | 2.36.18 | ssd1306 | a frame and a box | yes | yes |
| electroniccats/MPU6050 | 1.4.5 | mpu6050 | raw acceleration, rotation, temperature; not the DMP | yes | yes |
| adafruit/Adafruit_VL53L0X | 1.2.5 | vl53l0x | ST's own API: one range | no | yes |

- adafruit/Adafruit MAX1704X, STM32F411 and ESP32-C3: its `begin()` resets the part and wants the last byte of that command refused; Simora refuses an address, not a byte.
- adafruit/Adafruit FRAM I2C, ESP32-C3: its `begin()` asks the reserved address 7Ch for the identity, which QEMU's I2C unit does not offer to a part.
- adafruit/Adafruit_VL53L0X, STM32F411: it asks 200 times whether a measurement is there, without a pause; on the chip that is more than 30 ms of I2C, in Simora's STM32 none.
