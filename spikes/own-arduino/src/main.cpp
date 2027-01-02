// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The buses through Arduino's own calls (Wire, SPI, Serial1, analogRead, analogWrite) and two libraries of PlatformIO's registry as they are, one sketch for the
// ESP32 family, STM32, the nRF52840 and the SAM D21, without Verino. A 24LC256 (0x50), a BME280 (0x76) and an SSD1306 (0x3C) on I2C, a W25Q32 on SPI, a Modbus meter on the
// second UART. Prints a line "BUS HOW ok", what it read, or what went wrong: CORE the core's calls, LIB a library.
#include <Arduino.h>
#include <SPI.h>
#include <Wire.h>
#ifndef NO_LIBRARIES
#include <Adafruit_BME280.h>
#ifndef NO_DISPLAY
#include <Adafruit_SSD1306.h>
#endif
#endif

#if defined(ARDUINO_ARCH_STM32)
#if defined(STM32G4xx)
enum { SDA_ = PB9, SCL_ = PB8 }; // I2C1 has no SCL on PB6 here
#else
enum { SDA_ = PB7, SCL_ = PB6 };
#endif
enum { SCK_ = PA5, MOSI_ = PA7, MISO_ = PA6, CS = PA4, VOLTS_A = PA0, VOLTS_B = PA1, WAVE = PA8 };
Uart peer(PEER_RX, PEER_TX);
#elif defined(NRF52)
enum { CS = 10, VOLTS_A = A0, VOLTS_B = A1, WAVE = 3 }; // the variant's numbers; Wire and SPI are where it puts them
#elif defined(ARDUINO_ARCH_SAMD)
enum { CS = 10, VOLTS_A = A0, VOLTS_B = A1, WAVE = 3 };
#define peer Serial1
#elif CONFIG_IDF_TARGET_ESP32
enum { SDA_ = 21, SCL_ = 22, SCK_ = 18, MOSI_ = 23, MISO_ = 19, CS = 5, VOLTS_A = 34, VOLTS_B = 35, WAVE = 25, RX_ = 16, TX_ = 17 };
#elif CONFIG_IDF_TARGET_ESP32S3
enum { SDA_ = 8, SCL_ = 9, SCK_ = 12, MOSI_ = 11, MISO_ = 13, CS = 10, VOLTS_A = 1, VOLTS_B = 2, WAVE = 21, RX_ = 18, TX_ = 17 };
#else // C3, C5, C6
enum { SDA_ = 4, SCL_ = 5, SCK_ = 6, MOSI_ = 7, MISO_ = 2, CS = 10, VOLTS_A = 3, VOLTS_B = 1, WAVE = 0, RX_ = 8, TX_ = 9 };
#endif
#if defined(ARDUINO_ARCH_ESP32)
#define peer Serial1
#endif

static void row(const char *bus, const char *wrong) {
    Serial.print(bus);
    Serial.print(" CORE ");
    Serial.println(wrong ? wrong : "ok");
}

static bool same(const uint8_t *in, int seed) {
    for (int i = 0; i < 16; i++)
        if (in[i] != (uint8_t)(seed + i * 7)) return false;
    return true;
}

// 16 bytes to a page of the EEPROM, asked until it answers again, read back
static const char *i2c_row() {
    Wire.beginTransmission(0x50);
    Wire.write((uint8_t)1);
    Wire.write((uint8_t)0);
    for (int i = 0; i < 16; i++) Wire.write((uint8_t)(3 + i * 7));
    if (Wire.endTransmission() != 0) return "write refused";
    unsigned long from = millis();
    for (;;) {
        Wire.beginTransmission(0x50);
        if (Wire.endTransmission() == 0) break;
        if (millis() - from > 20) return "never ready";
    }
    if (millis() - from < 3) return "written at once";
    Wire.beginTransmission(0x50);
    Wire.write((uint8_t)1);
    Wire.write((uint8_t)0);
    if (Wire.endTransmission(false) != 0) return "address refused";
    if (Wire.requestFrom(0x50, 16) != 16) return "short read";
    uint8_t in[16];
    for (int i = 0; i < 16; i++) in[i] = Wire.read();
    return same(in, 3) ? NULL : "other bytes";
}

static void select(bool on) {
    if (on) SPI.beginTransaction(SPISettings(4000000, MSBFIRST, SPI_MODE0));
    digitalWrite(CS, on ? LOW : HIGH);
    if (!on) SPI.endTransaction();
}

static uint8_t flash_status() {
    select(true);
    SPI.transfer(0x05);
    uint8_t s = SPI.transfer(0);
    select(false);
    return s;
}

// identity, 16 bytes programmed byte by byte, read back as a block
static const char *spi_row() {
    select(true);
    SPI.transfer(0x9F);
    uint8_t maker = SPI.transfer(0);
    uint16_t part = SPI.transfer16(0);
    select(false);
    if (maker != 0xEF || part != 0x4016) return "other identity";
    select(true);
    SPI.transfer(0x06);
    select(false);
    select(true);
    SPI.transfer(0x02);
    SPI.transfer(0);
    SPI.transfer16(0x0100);
    for (int i = 0; i < 16; i++) SPI.transfer((uint8_t)(90 + i * 7));
    select(false);
    unsigned long from = millis();
    while (flash_status() & 1)
        if (millis() - from > 100) return "never ready";
    uint8_t in[16] = {0};
    select(true);
    SPI.transfer(0x03);
    SPI.transfer(0);
    SPI.transfer16(0x0100);
    SPI.transfer(in, sizeof in);
    select(false);
    return same(in, 90) ? NULL : "other bytes";
}

#ifndef NO_PEER
// Modbus RTU: unit 1, input registers 0 and 1; the meter says 2301 and 500
static const char *uart_row() {
    static const uint8_t ask[] = {0x01, 0x04, 0x00, 0x00, 0x00, 0x02, 0x71, 0xCB};
    uint8_t in[9];
    while (peer.available()) peer.read();
    peer.write(ask, sizeof ask);
    peer.flush();
    peer.setTimeout(300);
    if (peer.readBytes(in, sizeof in) != sizeof in) return "no answer";
    return in[0] == 1 && in[1] == 4 && in[2] == 4 && (in[3] << 8 | in[4]) == 2301 && (in[5] << 8 | in[6]) == 500 ? NULL : "other answer";
}
#endif

static void adc_row() {
    Serial.print("ADC CORE ");
    Serial.print(analogRead(VOLTS_A));
    Serial.print(" ");
#if defined(ARDUINO_ARCH_ESP32)
    Serial.print(analogRead(VOLTS_B));
    Serial.print(" raw, ");
    Serial.print(analogReadMilliVolts(VOLTS_A));
    Serial.print(" ");
    Serial.print(analogReadMilliVolts(VOLTS_B));
    Serial.println(" mV");
#else
    Serial.println(analogRead(VOLTS_B));
#endif
}

#ifndef NO_LIBRARIES
static Adafruit_BME280 bme;
#ifndef NO_DISPLAY
static Adafruit_SSD1306 oled(128, 64, &Wire, -1);
#endif

static void library_rows() {
    if (!bme.begin(0x76, &Wire)) {
        Serial.println("BME280 LIB not found");
    } else {
        delay(150); // the library starts it in normal mode
        Serial.print("BME280 LIB ");
        Serial.print(bme.readTemperature(), 1);
        Serial.print(" ");
        Serial.print(bme.readHumidity(), 0);
        Serial.print(" ");
        Serial.println(bme.readPressure() / 100, 0);
    }
#ifdef NO_DISPLAY
    Serial.println("SSD1306 LIB not built");
#else
    if (!oled.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
        Serial.println("SSD1306 LIB no memory");
        return;
    }
    oled.clearDisplay();
    oled.drawRect(0, 0, 128, 64, SSD1306_WHITE);
    oled.fillRect(10, 20, 30, 8, SSD1306_WHITE);
    oled.setTextColor(SSD1306_WHITE);
    oled.setCursor(60, 40);
    oled.print("own");
    oled.display();
    Serial.println("SSD1306 LIB ok");
#endif
}
#endif

void setup() {
    Serial.begin(115200);
    Serial.println("START");
    pinMode(CS, OUTPUT);
    digitalWrite(CS, HIGH);
#if defined(ARDUINO_ARCH_STM32)
    Wire.setSDA(SDA_);
    Wire.setSCL(SCL_);
    SPI.setSCLK(SCK_);
    SPI.setMOSI(MOSI_);
    SPI.setMISO(MISO_);
#endif
#if defined(ARDUINO_ARCH_ESP32)
    Wire.begin(SDA_, SCL_);
    SPI.begin(SCK_, MISO_, MOSI_);
    peer.begin(9600, SERIAL_8N1, RX_, TX_);
#else
    Wire.begin();
#if defined(NRF52)
    pinMode(PIN_SPI_SCK, OUTPUT); // the core leaves them inputs; the data sheet asks for outputs (nRF52840 PS, SPI: GPIO configuration)
    pinMode(PIN_SPI_MOSI, OUTPUT);
    pinMode(WAVE, OUTPUT); // the same for the PWM's pin
#endif
    SPI.begin();
#ifndef NO_PEER
    peer.begin(9600);
#endif
#endif
    analogReadResolution(12);
    row("I2C", i2c_row());
    row("SPI", spi_row());
#ifndef NO_PEER
    row("UART", uart_row());
#endif
    adc_row();
#ifndef NO_LIBRARIES
    library_rows();
#endif
    for (int part = 64; part <= 179; part += 115) { // of 256, or of 255 where the core counts so
#if defined(ARDUINO_ARCH_STM32)
        analogWriteFrequency(1000);
#endif
        analogWrite(WAVE, part);
        row(part == 64 ? "PWM1" : "PWM2", NULL);
        delay(400); // what the pin does now is looked at from outside
    }
    Serial.println("END");
}

void loop() {}
