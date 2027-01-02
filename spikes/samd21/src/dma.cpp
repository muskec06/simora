// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The SAM D21's DMAC by its registers: memory to memory with CRC-32 (the check value of "123456789"), SPI both ways with a W25Q32 (cs D10), UART out, I2C (a 24LC256) out and in,
// linked descriptors; and a W5500's version register on the same SPI bus (cs D9).
#include <Arduino.h>
#include <SPI.h>
#include <Wire.h>

struct __attribute__((packed, aligned(16))) Descriptor {
  uint16_t ctrl, count;
  uint32_t from, to, next;
};
static volatile Descriptor first[12], back[12];
static Descriptor second;
static uint8_t in[64], out[64];

static void said(const char *name, bool ok, uint32_t got = 0) {
  Serial.print(name);
  Serial.print(ok ? " ok" : " is wrong: 0x");
  if (ok) Serial.println(); else Serial.println(got, HEX);
}

static void set(volatile Descriptor &d, const volatile void *from, bool from_moves, volatile void *to, bool to_moves, int count, int size = 1, uint32_t next = 0) {
  d.ctrl = DMAC_BTCTRL_VALID | (size >> 1) << 8 | (from_moves ? DMAC_BTCTRL_SRCINC : 0) | (to_moves ? DMAC_BTCTRL_DSTINC : 0);
  d.count = count;
  d.from = (uint32_t)from + (from_moves ? count * size : 0);   // the address after the last beat (19.6.2.7)
  d.to = (uint32_t)to + (to_moves ? count * size : 0);
  d.next = next;
}

static void start(int channel, uint32_t trigger, uint32_t act) {
  DMAC->CHID.reg = channel;
  DMAC->CHCTRLA.reg = 0;
  DMAC->CHINTFLAG.reg = 7;
  DMAC->CHCTRLB.reg = DMAC_CHCTRLB_TRIGSRC(trigger) | act;
  DMAC->CHCTRLA.reg = DMAC_CHCTRLA_ENABLE;
}

static bool done(int channel, uint32_t ms = 50) {
  const uint32_t from = millis();
  for (;;) {
    DMAC->CHID.reg = channel;
    if (DMAC->CHINTFLAG.reg & DMAC_CHINTFLAG_TCMPL) return true;
    if (millis() - from > ms) return false;
  }
}

static void spi_dma(const uint8_t *tx, uint8_t *rx, int n) {
  Sercom *s = SERCOM4;
  set(first[1], (const void *)&s->SPI.DATA.reg, false, rx, true, n);
  set(first[2], tx, true, (void *)&s->SPI.DATA.reg, false, n);
  start(1, SERCOM4_DMAC_ID_RX, DMAC_CHCTRLB_TRIGACT_BEAT);
  start(2, SERCOM4_DMAC_ID_TX, DMAC_CHCTRLB_TRIGACT_BEAT);
  done(1);
}

static void memory_rows() {
  static const char text[] = "123456789";
  DMAC->CTRL.bit.CRCENABLE = 0;
  DMAC->CRCCTRL.reg = DMAC_CRCCTRL_CRCBEATSIZE_BYTE | DMAC_CRCCTRL_CRCPOLY_CRC32 | DMAC_CRCCTRL_CRCSRC(0x20);
  DMAC->CRCCHKSUM.reg = 0xFFFFFFFF;
  DMAC->CTRL.bit.CRCENABLE = 1;
  set(first[0], text, true, in, true, 9);
  start(0, 0, DMAC_CHCTRLB_TRIGACT_BLOCK);
  DMAC->SWTRIGCTRL.reg = 1;
  said("copy", done(0) && memcmp(in, text, 9) == 0);
  said("CRC-32", DMAC->CRCCHKSUM.reg == 0xCBF43926, DMAC->CRCCHKSUM.reg);
  for (int i = 0; i < 32; i++) out[i] = i * 5;
  set(second, out + 16, true, in + 20, true, 4, 4);
  set(first[0], out, true, in, true, 4, 4, (uint32_t)&second);
  start(0, 0, DMAC_CHCTRLB_TRIGACT_TRANSACTION);
  DMAC->SWTRIGCTRL.reg = 1;
  said("two blocks", done(0) && memcmp(in, out, 16) == 0 && memcmp(in + 20, out + 16, 16) == 0);
}

static void spi_rows() {
  SPI.begin();
  pinMode(10, OUTPUT);
  pinMode(9, OUTPUT);
  digitalWrite(10, HIGH);
  digitalWrite(9, HIGH);
  SPI.beginTransaction(SPISettings(4000000, MSBFIRST, SPI_MODE0));
  memset(out, 0, sizeof out);
  out[0] = 0x9F;
  const uint32_t from = micros();
  digitalWrite(10, LOW);
  spi_dma(out, in, 32);
  digitalWrite(10, HIGH);
  const uint32_t us = micros() - from;
  said("flash identity", in[1] == 0xEF && in[2] == 0x40 && in[3] == 0x16, in[1] << 16 | in[2] << 8 | in[3]);
  said("SPI time", us >= 64 && us < 64 + 40, us);   // 32 bytes at 4 MHz
  out[0] = 0x00, out[1] = 0x39, out[2] = 0x01;      // VERSIONR of the common block
  digitalWrite(9, LOW);
  spi_dma(out, in, 4);
  digitalWrite(9, HIGH);
  said("W5500 version", in[3] == 0x04, in[3]);
  SPI.endTransaction();
}

static void uart_row() {
  static const char text[] = "from the DMAC\r\n";
  Serial.flush();
  set(first[3], text, true, (void *)&SERCOM5->USART.DATA.reg, false, sizeof text - 1);
  start(3, SERCOM5_DMAC_ID_TX, DMAC_CHCTRLB_TRIGACT_BEAT);
  done(3);
  delay(2);
}

static bool i2c_address(uint8_t address, int n) {
  Sercom *s = SERCOM3;
  s->I2CM.ADDR.reg = (uint32_t)n << 16 | SERCOM_I2CM_ADDR_LENEN | address;
  while (s->I2CM.SYNCBUSY.bit.SYSOP) {}
  return true;
}

static void i2c_rows() {
  Wire.begin();
  for (int i = 0; i < 16; i++) out[2 + i] = 100 + 3 * i;
  out[0] = 2, out[1] = 0;
  set(first[4], out, true, (void *)&SERCOM3->I2CM.DATA.reg, false, 18);
  start(4, SERCOM3_DMAC_ID_TX, DMAC_CHCTRLB_TRIGACT_BEAT);
  i2c_address(0x50 << 1, 18);
  said("I2C out", done(4));
  delay(10);
  Wire.beginTransmission(0x50);
  Wire.write((uint8_t)2);
  Wire.write((uint8_t)0);
  Wire.endTransmission();
  memset(in, 0, sizeof in);
  set(first[5], (const void *)&SERCOM3->I2CM.DATA.reg, false, in, true, 16);
  start(5, SERCOM3_DMAC_ID_RX, DMAC_CHCTRLB_TRIGACT_BEAT);
  i2c_address(0x50 << 1 | 1, 16);
  said("I2C in", done(5) && memcmp(in, out + 2, 16) == 0, in[0]);
}

static void bad_row() {
  memset((void *)&first[6], 0, 16);
  start(6, 0, DMAC_CHCTRLB_TRIGACT_BLOCK);
  DMAC->SWTRIGCTRL.reg = 1 << 6;
  DMAC->CHID.reg = 6;
  said("no descriptor", DMAC->CHINTFLAG.bit.SUSP && DMAC->CHSTATUS.bit.FERR);
}

void setup() {
  Serial.begin(115200);
  Serial.println("START dma");
  PM->AHBMASK.reg |= PM_AHBMASK_DMAC;
  PM->APBBMASK.reg |= PM_APBBMASK_DMAC;
  DMAC->BASEADDR.reg = (uint32_t)first;
  DMAC->WRBADDR.reg = (uint32_t)back;
  DMAC->CTRL.reg = DMAC_CTRL_DMAENABLE | DMAC_CTRL_LVLEN(0xF);
  memory_rows();
  spi_rows();
  uart_row();
  i2c_rows();
  bad_row();
  Serial.println("END");
}

void loop() {}
