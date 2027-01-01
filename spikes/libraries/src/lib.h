// Simora phase 46/03: one line per library, "LIB <name> <values>", which the scenario compares with what it set.
#pragma once
#include <Arduino.h>
#include <SPI.h>
#include <Wire.h>

// The same list as PINS in gen.py; P8 to P10 are the C3's SPI pins: only for a sketch without SPI.
#ifdef ARDUINO_ARCH_STM32
#define P0 PA4
#define P1 PB0
#define P2 PB1
#define P3 PB10
#define P4 PB12
#define P5 PB13
#define P6 PB14
#define P7 PB15
#define P8 PA8
#define P9 PB3
#define P10 PB4
#else
#define P0 7
#define P1 3
#define P2 2
#define P3 1
#define P4 0
#define P5 10
#define P6 8
#define P7 9
#define P8 4
#define P9 5
#define P10 6
#endif

inline void value(float x, int digits = 1) { Serial.print(' '); Serial.print(x, digits); }
inline void head(const char *name) { Serial.print("LIB "); Serial.print(name); }
inline bool begun(const char *name, bool ok) {
  if (!ok) { head(name); Serial.println(" did not begin"); }
  return ok;
}
