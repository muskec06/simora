// Simora phase 44/03: one Modbus request over an RS-485 transceiver, DE and /RE on one pin; the Arduino core only. EARLY puts DE low 4.7 ms after write(), in
// the middle of the fifth byte of eight: it arrives broken, and the rest is lost. SILENT never drives the line; DEAF keeps driving it while the meter answers.
// BY_UNIT: USART1 of the STM32G071 works DE itself (CR3.DEM, PA12 with AF1).
#include <Arduino.h>

#ifdef ARDUINO_ARCH_STM32
Uart Bus(RX_PIN, TX_PIN);
#define BUS_BEGIN() Bus.begin(9600)
#elif defined(ARDUINO_ARCH_ESP32)
HardwareSerial Bus(1);
#define BUS_BEGIN() Bus.begin(9600, SERIAL_8N1, RX_PIN, TX_PIN)
#else
#define Bus Serial2
#define BUS_BEGIN() Bus.begin(9600)
#endif

static uint16_t crc16(const uint8_t *d, size_t n) {
  uint16_t c = 0xFFFF;
  while (n--) {
    c ^= *d++;
    for (int b = 0; b < 8; ++b) c = (c & 1) ? (c >> 1) ^ 0xA001 : c >> 1;
  }
  return c;
}

void setup() {
  Serial.begin(115200);
  pinMode(DE_PIN, OUTPUT);
  digitalWrite(DE_PIN, LOW);
  BUS_BEGIN();
#ifdef BY_UNIT
  GPIOA->AFR[1] = (GPIOA->AFR[1] & ~(15u << 16)) | 1u << 16;
  GPIOA->MODER = (GPIOA->MODER & ~(3u << 24)) | 2u << 24;
  USART1->CR1 &= ~USART_CR1_UE;
  USART1->CR3 |= USART_CR3_DEM;
  USART1->CR1 |= USART_CR1_UE;
#endif
}

void loop() {
  uint8_t f[16] = {1, 4, 0, 0, 0, 1};   // unit 1, read input register 0
  const uint16_t c = crc16(f, 6);
  f[6] = c & 0xFF;
  f[7] = c >> 8;
#ifndef SILENT
  digitalWrite(DE_PIN, HIGH);
#endif
  Bus.write(f, 8);
#ifdef EARLY
  delayMicroseconds(4700);
#else
  Bus.flush();
#endif
#ifndef DEAF
  digitalWrite(DE_PIN, LOW);
#endif
  size_t n = 0;
  for (uint32_t t = millis(); millis() - t < 100 && n < 7;)
    if (Bus.available()) f[n++] = Bus.read();
  char text[48];
  const bool good = n == 7 && crc16(f, 5) == (uint16_t)(f[5] | f[6] << 8);
  snprintf(text, sizeof text, good ? "meter: %u.%u V" : "meter: no answer (%u bytes)", good ? ((f[3] << 8 | f[4]) / 10) : (unsigned)n, (f[3] << 8 | f[4]) % 10);
  Serial.println(text);
  delay(200);
}
