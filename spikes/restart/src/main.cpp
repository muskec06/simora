// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// What many sketches do about a sensor that is not there: say so and start the chip again, for ever. The pins stand only between the set-up and the next start.
#include <Arduino.h>
#include <Wire.h>

#if defined(ARDUINO_ARCH_STM32)
enum { SDA_ = PB7, SCL_ = PB6, LED = PA8 };
#elif defined(NRF52)
enum { LED = 3 }; // the variant's number; Wire is where it puts it
#elif CONFIG_IDF_TARGET_ESP32
enum { SDA_ = 21, SCL_ = 22, LED = 25 };
#else // C3, C6
enum { SDA_ = 4, SCL_ = 5, LED = 0 };
#endif
#ifndef WAIT_MS
#define WAIT_MS 0
#endif

void setup() {
    Serial.begin(115200);
    pinMode(LED, OUTPUT);
#if defined(ARDUINO_ARCH_STM32)
    Wire.setSDA(SDA_);
    Wire.setSCL(SCL_);
    Wire.begin();
#elif defined(NRF52)
    Wire.begin();
#else
    Wire.begin(SDA_, SCL_);
#endif
    Wire.beginTransmission(0x76);
    if (Wire.endTransmission() != 0) {
        Serial.println("no sensor, starting again");
        Serial.flush();
        if (WAIT_MS)
            delay(WAIT_MS);
#if defined(ARDUINO_ARCH_ESP32)
        ESP.restart();
#else
        NVIC_SystemReset();
#endif
    }
    Serial.println("sensor found");
}

void loop() { delay(100); }
