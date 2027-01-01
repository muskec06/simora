// Simora phase 46/03: one line per library, "LIB <name> <values>", which the scenario compares with what it set.
#pragma once
#include <Arduino.h>
#include <Wire.h>

inline void value(float x, int digits = 1) { Serial.print(' '); Serial.print(x, digits); }
inline void head(const char *name) { Serial.print("LIB "); Serial.print(name); }
inline bool begun(const char *name, bool ok) {
  if (!ok) { head(name); Serial.println(" did not begin"); }
  return ok;
}
