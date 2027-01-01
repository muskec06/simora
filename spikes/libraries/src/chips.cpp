#include "lib.h"
#include <Adafruit_FRAM_I2C.h>
#include <Adafruit_MCP23X08.h>
#include <Adafruit_MCP23X17.h>
#include <Adafruit_MCP4725.h>
#include <Adafruit_PWMServoDriver.h>
#include <I2C_eeprom.h>
#include <LiquidCrystal_PCF8574.h>
#include <PCF8574.h>
#include <TCA9548.h>
#include <TCA9555.h>
#include <U8g2lib.h>

Adafruit_MCP23X17 wide;
Adafruit_MCP23X08 narrow;
PCF8574 quasi(0x22);
TCA9555 sixteen(0x24);
TCA9548 mux(0x70);
Adafruit_MCP4725 dac;
Adafruit_PWMServoDriver servos(0x42);
I2C_eeprom eeprom(0x50, I2C_DEVICESIZE_24LC256);
Adafruit_FRAM_I2C fram;
LiquidCrystal_PCF8574 lcd(0x27);
U8G2_SSD1306_128X64_NONAME_F_HW_I2C oled(U8G2_R0);

void setup() {
  Serial.begin(115200);
  Wire.begin();
  if (begun("mcp23017", wide.begin_I2C(0x20))) {
    wide.pinMode(0, OUTPUT);
    wide.digitalWrite(0, HIGH);
    wide.pinMode(8, INPUT_PULLUP);
    wide.pinMode(9, INPUT_PULLUP);
    head("mcp23017"); value(wide.digitalRead(8), 0); value(wide.digitalRead(9), 0); Serial.println();
  }
  if (begun("mcp23008", narrow.begin_I2C(0x21))) {
    narrow.pinMode(0, OUTPUT);
    narrow.digitalWrite(0, HIGH);
    narrow.pinMode(6, INPUT);
    narrow.pinMode(7, INPUT);
    head("mcp23008"); value(narrow.digitalRead(6), 0); value(narrow.digitalRead(7), 0); Serial.println();
  }
  if (begun("pcf8574", quasi.begin(0xFE))) {
    head("pcf8574"); value(quasi.read(6), 0); value(quasi.read(7), 0); Serial.println();
  }
  if (begun("tca9555", sixteen.begin())) {
    sixteen.pinMode16(0xFFFE);
    sixteen.write1(0, HIGH);
    head("tca9555"); value(sixteen.read1(14), 0); value(sixteen.read1(15), 0); Serial.println();
  }
  if (begun("tca9548a", mux.begin())) {   // a light sensor behind channel 3 only
    head("tca9548a");
    for (uint8_t channel = 2; channel < 5; channel++) { mux.selectChannel(channel); value(mux.isConnected(0x23), 0); }
    mux.disableAllChannels();
    Serial.println();
  }
  if (begun("mcp4725", dac.begin(0x60))) {
    dac.setVoltage(2048, false);
    head("mcp4725"); Serial.println(" set");
  }
  if (begun("pca9685", servos.begin())) {
    servos.setPWMFreq(50);
    servos.setPWM(4, 0, 307);
    head("pca9685"); value(servos.getPWM(4, true), 0); Serial.println();
  }
  if (begun("24lc256", eeprom.begin())) {
    uint8_t out[100], in[100];
    for (int i = 0; i < 100; i++) out[i] = i * 7;
    const int wrong = eeprom.writeBlock(30, out, 100);   // across two page ends
    eeprom.readBlock(30, in, 100);
    head("24lc256"); value(wrong, 0); value(memcmp(in, out, 100) != 0, 0); value(eeprom.readByte(31), 0); Serial.println();
  }
  if (begun("mb85rc256v", fram.begin(0x51))) {
    uint8_t out[20], in[20];
    for (int i = 0; i < 20; i++) out[i] = 200 - i;
    fram.write(0x7FF0, out, 16);
    fram.read(0x7FF0, in, 16);
    head("mb85rc256v"); value(memcmp(in, out, 16) != 0, 0); value(in[15], 0); Serial.println();
  }
  lcd.begin(16, 2);
  lcd.setBacklight(255);
  lcd.print("Hello, Simora!");
  lcd.setCursor(3, 1);
  lcd.print("line two");
  head("lcd1602"); Serial.println(" written");
  if (begun("ssd1306-u8g2", oled.begin())) {
    oled.clearBuffer();
    oled.drawFrame(0, 0, 128, 64);
    oled.drawBox(10, 20, 30, 8);
    oled.sendBuffer();
    head("ssd1306-u8g2"); Serial.println(" drawn");
  }
  Serial.println("LIB end");
}
void loop() {}
