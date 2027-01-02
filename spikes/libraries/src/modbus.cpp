#include "lib.h"
#include <ModbusMaster.h>

#ifdef ARDUINO_ARCH_STM32
Uart line(PA3, PA2);
#else
HardwareSerial &line = Serial1;
#endif
ModbusMaster meter;

void setup() {
  Serial.begin(115200);
#ifdef ARDUINO_ARCH_STM32
  line.begin(9600);
#else
  line.begin(9600, SERIAL_8N1, P0, P1);
#endif
  meter.begin(1, line);
  int read = meter.readInputRegisters(0, 2);
  head("modbusmaster"); value(read, 0); value(meter.getResponseBuffer(0), 0); value(meter.getResponseBuffer(1), 0);
  value(meter.writeSingleRegister(16, 1000), 0);
  meter.readHoldingRegisters(16, 1);
  value(meter.getResponseBuffer(0), 0); value(meter.readHoldingRegisters(100, 1), 0); Serial.println();   // 2: illegal data address
  Serial.println("LIB end");
}
void loop() {}
