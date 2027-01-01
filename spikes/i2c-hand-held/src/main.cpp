// Phase 41/03: an I2C bus by hand whose part holds a line. This driver gives up on SCL after 2 ms and frees a held SDA with clocks (UM10204 3.1.16).
// PATIENT: it waits for both lines without a limit, as many drivers do that were written from the specification alone.
#include <Arduino.h>

static const uint8_t IMU = 0x68;
static bool held;   // SCL did not rise in time

static void sda(int level) { digitalWrite(SDA_PIN, level); delayMicroseconds(5); }

static void scl(int level)
{
    digitalWrite(SCL_PIN, level);
    uint32_t from = micros();
    while (level && !digitalRead(SCL_PIN)) {
#ifndef PATIENT
        if (micros() - from > 2000) {
            held = true;
            break;
        }
#endif
    }
    (void)from;
    delayMicroseconds(5);
}

static bool put(uint8_t byte)
{
    for (int i = 7; i >= 0; i--) {
        sda(byte >> i & 1);
        scl(1);
        scl(0);
    }
    sda(1);
    scl(1);
    bool ack = digitalRead(SDA_PIN) == 0;
    scl(0);
    return ack;
}

static uint8_t get()
{
    uint8_t byte = 0;
    sda(1);
    for (int i = 0; i < 8; i++) {
        scl(1);
        byte = byte << 1 | digitalRead(SDA_PIN);
        scl(0);
    }
    scl(1);   // no acknowledge: the last byte
    scl(0);
    return byte;
}

static void start()
{
    sda(1);
    scl(1);
#ifdef PATIENT
    while (!digitalRead(SDA_PIN)) {
    }
#else
    int clocks = 0;
    while (!digitalRead(SDA_PIN) && !held && clocks < 9) {
        scl(0);
        scl(1);
        clocks++;
    }
    if (clocks) {
        char text[40];
        snprintf(text, sizeof text, "SDA was held, free after %d clocks", clocks);
        Serial.println(text);
    }
#endif
    sda(0);
    scl(0);
}

static void stop()
{
    sda(0);
    scl(1);
    sda(1);
}

void setup()
{
    Serial.begin(115200);
    pinMode(SDA_PIN, OUTPUT_OPEN_DRAIN);
    pinMode(SCL_PIN, OUTPUT_OPEN_DRAIN);
}

void loop()
{
    held = false;
    start();
    bool there = put(IMU << 1) && put(0x75);
    start();
    there = there && put(IMU << 1 | 1);
    uint8_t who = there ? get() : 0xFF;
    stop();
    char text[24];
    snprintf(text, sizeof text, held ? "SCL is held" : there ? "who %02X" : "nobody", who);
    Serial.println(text);
    delay(100);
}
