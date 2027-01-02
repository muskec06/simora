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
| adafruit/Adafruit MAX1704X | 1.0.3 | max17048 | cell voltage and charge | yes | yes |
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
| adafruit/Adafruit FRAM I2C | 2.0.3 | mb85rc256v | 16 bytes at the end, read back | yes | yes |
| mathertel/LiquidCrystal_PCF8574 | 2.3.0 | lcd1602 | two lines of text | yes | yes |
| olikraus/U8g2 | 2.36.18 | ssd1306 | a frame and a box | yes | yes |
| electroniccats/MPU6050 | 1.4.5 | mpu6050 | raw acceleration, rotation, temperature; not the DMP | yes | yes |
| adafruit/Adafruit_VL53L0X | 1.2.5 | vl53l0x | ST's own API: one range | yes | yes |
| adafruit/Adafruit MAX31855 library | 1.4.2 | max31855 | thermocouple and cold junction | yes | yes |
| robtillaart/MAX6675 | 0.3.4 | max6675 | thermocouple | yes | yes |
| adafruit/Adafruit MAX31865 library | 1.6.2 | max31865 | PT100, three wires | yes | yes |
| adafruit/Adafruit MCP3008 | 1.3.3 | mcp3008 | two channels, one differential | yes | yes |
| wollewald/ADS1220_WE | 1.0.25 | ads1220 | one single-ended, one differential with gain 128 | yes | yes |
| adafruit/Adafruit LIS3DH | 1.3.0 | lis3dh | acceleration, over SPI | yes | yes |
| adafruit/Adafruit MCP23017 Arduino Library | 2.3.2 | mcp23s17 | a pin set, two read | yes | yes |
| greiman/SdFat | 2.3.1 | sdcard | a file written, closed, read back | yes | yes |
| miguelbalboa/MFRC522 | 1.4.12 | mfrc522 | the number of a card | yes | yes |
| paulstoffregen/XPT2046_Touchscreen | 0.0.0-alpha+sha.26b691b2c8 | xpt2046 | where the pen is, its interrupt | yes | yes |
| adafruit/Adafruit ILI9341 | 1.7.1 | ili9341 | a box on black | no | yes |
| adafruit/Adafruit ST7735 and ST7789 Library | 1.12.0 | st7789 | a box on black; its rotation 0 is upside down to the picture that the part takes without MADCTL | no | yes |
| adafruit/Adafruit SPIFlash | 5.1.4 | w25q32 | its identity, a sector erased, 300 bytes over two page ends, read back | yes | no |
| jgromes/RadioLib | 8.0.0 | sx1262 | LoRa: one packet sent, one received | yes | yes |
| adafruit/DHT sensor library | 1.4.7 | dht22 | temperature and humidity | yes | yes |
| adafruit/DHT sensor library | 1.4.7 | dht11 | temperature and humidity | yes | yes |
| milesburton/DallasTemperature | 4.1.0 | ds18b20 | found on the wire, temperature (with OneWire 2.3.8) | yes | yes |
| bogde/HX711 | 0.7.5 | hx711 | the code of a 5 kg cell | yes | yes |
| martinsos/HCSR04 | 2.0.0 | hcsr04 | distance; it reckons with sound at 343 m/s, the part's data sheet with 340 | yes | yes |
| adafruit/MAX6675 library | 1.1.2 | max6675 | thermocouple, its own clock on pins | yes | yes |
| bodmer/TFT_eSPI | 2.5.43 | st7789 | a box on black | yes | no |
| fastled/FastLED | 3.10.10 | - | three LEDs of a WS2812 strip | no | yes |
| adafruit/Adafruit GPS Library | 1.9.0 | service | its settings heard, position, height, satellites | yes | yes |
| 4-20ma/ModbusMaster | 2.0.1 | service | two registers read, one written and read back, an address that is not there | yes | yes |
| thomasfredericks/Bounce2 | 2.72 | - | a button pressed and released | yes | yes |
| paulstoffregen/Encoder | 1.4.4 | - | one notch: four edges | no | yes |
| knolleary/PubSubClient | 2.8 | w5500 | MQTT over a W5500: one message each way | no | yes |
| 256dpi/MQTT | 2.6.0 | - | MQTT: one message each way | no | yes |
| arduino-libraries/ArduinoHttpClient | 0.6.2 | - | a GET | no | yes |
| bblanchon/ArduinoJson | 7.4.3 | service | the answer's numbers | no | yes |

- adafruit/Adafruit ILI9341, STM32F411: does not build with STM32duino 3, which has no wiring_private.h any more.
- adafruit/Adafruit ST7735 and ST7789 Library, STM32F411: does not build with STM32duino 3, which has no wiring_private.h any more.
- adafruit/Adafruit SPIFlash, ESP32-C3: on an ESP32 it reaches the chip's own flash only, whatever transport it is given.
- bodmer/TFT_eSPI, ESP32-C3: writes to address 10h on Arduino-ESP32 3 (its SPI_PORT is the new number, its register macro takes the old one); a chip stops there too.
- fastled/FastLED, STM32F411: does not build with STM32duino 3 (an ambiguous call in its own timer code).
- paulstoffregen/Encoder, STM32F411: does not build: 'Interrupts are unknown for this board' (its interrupt_pins.h).
- knolleary/PubSubClient, STM32F411: needs a network: Arduino's Ethernet library holds a GPL/LGPL file, so it was not taken; on the C3 the core's own ETH class drives the W5500.
- 256dpi/MQTT, STM32F411: needs a network: Arduino's Ethernet library holds a GPL/LGPL file, so it was not taken; on the C3 the core's own ETH class drives the W5500.
- arduino-libraries/ArduinoHttpClient, STM32F411: needs a network: Arduino's Ethernet library holds a GPL/LGPL file, so it was not taken; on the C3 the core's own ETH class drives the W5500.
- bblanchon/ArduinoJson, STM32F411: needs a network: Arduino's Ethernet library holds a GPL/LGPL file, so it was not taken; on the C3 the core's own ETH class drives the W5500.

## ESP-IDF components

The same for components of Espressif's registry, in ESP-IDF 6.1 programs on an ESP32-C3 (spikes/idf-*). Not taken: espressif/esp-modbus (an LGPL file in it).

| Component | Version | Part | What it does | ESP32-C3 |
| --- | --- | --- | --- | --- |
| esp-idf-lib/bmp280 | 1.0.9 | bmp280 | temperature and pressure | yes |
| esp-idf-lib/sht3x | 1.0.9 | sht3x | temperature and humidity | yes |
| esp-idf-lib/sht4x | 1.0.8 | sht4x | temperature and humidity | yes |
| esp-idf-lib/aht | 1.1.1 | aht20 | temperature and humidity | yes |
| esp-idf-lib/bh1750 | 1.1.9 | bh1750 | one measurement | yes |
| esp-idf-lib/ina219 | 1.0.8 | ina219 | voltage, shunt, current for its 0.1 ohm | yes |
| esp-idf-lib/ads111x | 1.2.2 | ads1115 | two single-ended, one differential | yes |
| esp-idf-lib/scd4x | 1.0.9 | scd4x | CO2, temperature, humidity; periodic mode | yes |
| esp-idf-lib/ds3231 | 1.1.9 | ds3231 | lost power, set, three seconds over the end of a 28 February, temperature | yes |
| esp-idf-lib/mcp23x17 | 1.2.1 | mcp23017 | a pin set, two read | yes |
| esp-idf-lib/pcf8574 | 1.0.11 | pcf8574 | the port written, two pins read | yes |
| esp-idf-lib/tca9548 | 1.0.8 | tca9548a | a part behind one of its channels | yes |
| esp-idf-lib/mcp4725 | 1.0.9 | mcp4725 | half of the scale | yes |
| esp-idf-lib/pca9685 | 1.0.9 | pca9685 | 50 Hz, a servo in the middle | yes |
| esp-idf-lib/hd44780 | 1.3.4 | lcd1602 | two lines of text | yes |
| espressif/mpu6050 | 1.2.1 | mpu6050 | acceleration, rotation, temperature | no |
| espressif/bh1750 | 2.0.0 | bh1750 | one measurement | yes |
| espressif/sht3x | 0.3.0 | sht3x | temperature and humidity | yes |
| espressif/max17048 | 0.2.0 | max17048 | cell voltage and charge | yes |
| espressif/mcp23017 | 0.2.0 | mcp23017 | a pin set, two read | yes |
| espressif/esp_io_expander_tca95xx_16bit | 2.0.2 | tca9555 | a pin set, two read | yes |
| espressif/lis2dh12 | 0.3.0 | lis3dh | acceleration; a LIS3DH answers, whose registers are those of the LIS2DH12 | yes |
| esp-idf-lib/dht | 1.3.0 | dht22 | temperature and humidity | yes |
| esp-idf-lib/dht | 1.3.0 | dht11 | temperature and humidity | yes |
| esp-idf-lib/hx711 | 1.1.2 | hx711 | the code of a 5 kg cell | yes |
| esp-idf-lib/ultrasonic | 2.0.0 | hcsr04 | distance; its speed of sound is not the data sheet's 340 m/s | yes |
| espressif/ds18b20 | 0.4.0 | ds18b20 | found on the wire, temperature (with onewire_bus 1.1.2) | yes |
| espressif/led_strip | 3.1.1 | - | three LEDs of a WS2812 strip | yes |
| espressif/button | 4.2.3 | - | a button pressed and released | yes |
| espressif/knob | 1.1.0 | - | one notch of four edges: two counts | yes |
| espressif/esp_lcd_ili9341 | 2.1.0 | ili9341 | a box on black | yes |
| atanisoft/esp_lcd_touch_xpt2046 | 1.0.6 | xpt2046 | where the pen is, in pixels of a 240 x 320 picture | yes |
| abobija/rc522 | 4.0.1 | mfrc522 | the number of a card | yes |
| esp-idf-lib/max31855 | 1.1.1 | max31855 | thermocouple and cold junction | yes |
| joltwallet/littlefs | 1.23.4 | - | a file in the chip's own flash: written, unmounted, mounted, read back | yes |
| lvgl/lvgl | 9.6.1 | ili9341 | a box on black through esp_lvgl_port 2.9.3 and esp_lcd_ili9341 | yes |
| espressif/mqtt | 1.2.0 | w5500 | MQTT over a W5500 (espressif/w5500 2.0.1): one message each way | yes |

- espressif/mpu6050: does not build with ESP-IDF 6.1: it includes driver/i2c.h without requiring the component that holds it.
