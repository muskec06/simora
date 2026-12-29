// Phase 35/03: three ways to drive an I2C bus by hand on the same two pins: U8g2's software I2C (a display), XantoI2C (single registers; a line is
// released by making it an input) and the lines below (a burst with the firmware's acknowledge; open-drain outputs).
#include <Arduino.h>
#include <U8g2lib.h>
#include <XantoI2C.h>

static U8G2_SSD1306_128X64_NONAME_F_SW_I2C oled(U8G2_R0, SCL_PIN, SDA_PIN, U8X8_PIN_NONE);
static XantoI2C bus(SCL_PIN, SDA_PIN, 2);
static const uint8_t IMU = 0x68;

static int one(uint8_t reg)   // -1: nobody there
{
    bus.start();
    bus.writeByte(IMU << 1);
    bool there = bus.readAck() == 0;
    if (there) {
        bus.writeByte(reg);
        bus.readAck();
        bus.start();
        bus.writeByte(IMU << 1 | 1);
        bus.readAck();
    }
    int got = there ? bus.readByte() : -1;
    if (there)
        bus.readNack();
    bus.stop();
    return got;
}

static bool set(uint8_t reg, uint8_t value)
{
    uint8_t bytes[] = {IMU << 1, reg, value};
    return bus.doStartWriteAckStop(bytes, sizeof bytes) == 0;
}

static void line(int pin, int level)
{
    digitalWrite(pin, level);
    delayMicroseconds(HALF_US);
}

static bool put(uint8_t byte)
{
    for (int i = 7; i >= 0; i--) {
        line(SDA_PIN, byte >> i & 1);
        line(SCL_PIN, 1);
        line(SCL_PIN, 0);
    }
    line(SDA_PIN, 1);
    line(SCL_PIN, 1);
    bool ack = digitalRead(SDA_PIN) == 0;
    line(SCL_PIN, 0);
    return ack;
}

static uint8_t get(bool more)
{
    uint8_t byte = 0;
    line(SDA_PIN, 1);
    for (int i = 0; i < 8; i++) {
        line(SCL_PIN, 1);
        byte = byte << 1 | digitalRead(SDA_PIN);
        line(SCL_PIN, 0);
    }
    line(SDA_PIN, !more);
    line(SCL_PIN, 1);
    line(SCL_PIN, 0);
    return byte;
}

static void begin()
{
    line(SDA_PIN, 1);
    line(SCL_PIN, 1);
    line(SDA_PIN, 0);
    line(SCL_PIN, 0);
}

static uint32_t burst(uint8_t reg, uint8_t *to, int count)   // the time of the read in microseconds
{
#ifndef NRF52
    pinMode(SDA_PIN, OUTPUT_OPEN_DRAIN);
    pinMode(SCL_PIN, OUTPUT_OPEN_DRAIN);
#else   // the nRF52's core has no such mode: DIR output, pull-up, S0D1
    NRF_GPIO->PIN_CNF[g_ADigitalPinMap[SDA_PIN]] = NRF_GPIO->PIN_CNF[g_ADigitalPinMap[SCL_PIN]] = 1 | 3 << 2 | 6 << 8;
#endif
    begin();
    put(IMU << 1);
    put(reg);
    begin();
    put(IMU << 1 | 1);
    uint32_t at = micros();
    for (int i = 0; i < count; i++)
        to[i] = get(i + 1 < count);
    at = micros() - at;
    line(SDA_PIN, 0);
    line(SCL_PIN, 1);
    line(SDA_PIN, 1);
    return at;
}

void setup()
{
    Serial.begin(115200);
    Serial.println("by hand");
    oled.begin();
    oled.drawFrame(0, 0, 128, 64);
    oled.drawBox(10, 20, 30, 8);
    oled.sendBuffer();
    Serial.println("drawn");
    int who = one(0x75);
    char text[48];
    snprintf(text, sizeof text, "who %02X", who & 0xFF);
    Serial.println(who < 0 ? "nobody" : text);
    Serial.println(set(0x6B, 0x01) && one(0x6B) == 0x01 ? "awake" : "not set");
}

void loop()
{
    uint8_t d[14];
    uint32_t us = burst(0x3B, d, sizeof d);
    int16_t x = d[0] << 8 | d[1], z = d[4] << 8 | d[5];
    char text[64];
    snprintf(text, sizeof text, "x %d z %d mg, %lu kHz", (int)(x * 1000L / 16384), (int)(z * 1000L / 16384), (unsigned long)(sizeof d * 9 * 1000UL / us));
    Serial.println(text);
    delay(200);
}
