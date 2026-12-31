// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The cycles of ten SysTick periods, asleep in WFI and awake, as microseconds at the core's clock; then a pin that is high for 200 us and low for 300 us,
// timed by delayMicroseconds(). BROKEN: the counter is stopped while the core sleeps, and the pin is high for 210 us.
#include <Arduino.h>

static uint32_t ten_ticks(bool sleep) {
    uint32_t tick = HAL_GetTick();
    while (HAL_GetTick() == tick) {
    }
    uint32_t from = DWT->CYCCNT;
    tick = HAL_GetTick();
    while (HAL_GetTick() - tick < 10) {
        if (sleep) {
#ifdef BROKEN
            DWT->CTRL &= ~DWT_CTRL_CYCCNTENA_Msk;
#endif
            __WFI();
#ifdef BROKEN
            DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
#endif
        }
    }
    return (DWT->CYCCNT - from) / (SystemCoreClock / 1000000);
}

void setup() {
    Serial.begin(115200);
    pinMode(PA8, OUTPUT);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    Serial.print("awake ");
    Serial.print(ten_ticks(false));
    Serial.print(" us, asleep ");
    Serial.print(ten_ticks(true));
    Serial.println(" us");
}

void loop() {
    digitalWrite(PA8, HIGH);
#ifdef BROKEN
    delayMicroseconds(210);
#else
    delayMicroseconds(200);
#endif
    digitalWrite(PA8, LOW);
    delayMicroseconds(300);
}
