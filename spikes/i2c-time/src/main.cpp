// 200 reads of one byte from a 24LC256 that go on where the last one ended, at 100 kHz and at 400 kHz. On the wire each is START, address and
// acknowledge, a byte and its acknowledge, STOP: 20 clocks.
#include <Arduino.h>
#include <Wire.h>

#if defined(STM32F411xE)
HardwareSerial& out = Serial1;
#else
HardwareSerial& out = Serial;
#endif

static unsigned long reads(uint32_t hz) {
    Wire.setClock(hz);
    unsigned long start = micros();
    for (int i = 0; i < 200; i++) {
        Wire.requestFrom(0x50, 1);
        Wire.read();
    }
    return (micros() - start) / 200;
}

void setup() {
    out.begin(115200);
    Wire.begin();
    unsigned long slow = reads(100000), fast = reads(400000);
    out.print("read ");
    out.print(slow);
    out.print(" us, ");
    out.print(fast);
    out.println(" us");
}

void loop() {}
