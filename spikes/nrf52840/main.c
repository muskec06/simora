/* Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
 * Simora 6/05a: what of the nRF52840 works in Renode. Registers only, sequences from the nRF52840 Product Specification
 * (v1.1); every wait has an end, so a missing peripheral prints "gap" instead of hanging. One line per check:
 * "<name> ok ..." or "<name> gap ...". P0.26 SDA, P0.27 SCL; P0.13 MOSI, P0.14 SCK, P0.15 MISO,
 * chip selects P0.16 (unit 2), P0.18 (0), P0.20 (1), P0.22 (3); P0.11 input. */
#include <stdint.h>
#include <string.h>
#include "nrf.h"

static volatile uint32_t ms, edges, port_events, done;

/* In place of the MDK's system_nrf52840.c: the FPU on. A real chip also needs its errata workarounds and the crystal. */
uint32_t SystemCoreClock = 64000000;
void SystemInit(void) { SCB->CPACR |= 0xFu << 20; __DSB(); __ISB(); }

/* --- console: UART0, the UART without DMA --- */
static void put(char c) {
  NRF_UART0->EVENTS_TXDRDY = 0;
  NRF_UART0->TXD = (uint8_t)c;
  for (int n = 100000; n && !NRF_UART0->EVENTS_TXDRDY; --n) {}
}
static void say(const char *s) { while (*s) put(*s++); }
static void hex(uint32_t v) {
  say(" ");
  for (int i = 28; i >= 0; i -= 4) put("0123456789abcdef"[v >> i & 15]);
}
static void result(const char *name, int ok, uint32_t v) {
  say(name); say(ok ? " ok" : " gap"); hex(v); say("\n");
}

/* --- time: RTC1 on the 32768 Hz clock, a compare interrupt per millisecond step --- */
void RTC1_IRQHandler(void) {
  NRF_RTC1->EVENTS_COMPARE[0] = 0;
  (void)NRF_RTC1->EVENTS_COMPARE[0];
  done = 1;
}
static void sleep_ticks(uint32_t t) {
  done = 0;
  NRF_RTC1->CC[0] = (NRF_RTC1->COUNTER + t) & 0xFFFFFF;
  while (!done) __WFI();
}
static uint32_t us(void) { NRF_TIMER1->TASKS_CAPTURE[0] = 1; return NRF_TIMER1->CC[0]; }
static int until(volatile uint32_t *event, uint32_t limit_us) {
  for (uint32_t t = us(); us() - t < limit_us;) if (*event) return 1;
  return 0;
}

/* --- TWI, the I2C master without DMA --- */
static int twi_failed(NRF_TWI_Type *t) {         /* the master waits for STOP after a NACK, and START for STOPPED */
  const int code = -(int)(0x100 | t->ERRORSRC);
  t->TASKS_STOP = 1;
  until(&t->EVENTS_STOPPED, 2000);
  return code;
}
static int twi_read(uint8_t addr, uint8_t reg, uint8_t *b, int n) {
  NRF_TWI_Type *t = NRF_TWI0;
  t->ADDRESS = addr;
  t->EVENTS_TXDSENT = t->EVENTS_RXDREADY = t->EVENTS_ERROR = t->EVENTS_STOPPED = 0;
  t->ERRORSRC = 7;
  t->SHORTS = 0;
  t->TASKS_STARTTX = 1;
  t->TXD = reg;
  if (!until(&t->EVENTS_TXDSENT, 2000) || t->EVENTS_ERROR) return twi_failed(t);
  t->SHORTS = n == 1 ? TWI_SHORTS_BB_STOP_Msk : TWI_SHORTS_BB_SUSPEND_Msk;
  t->TASKS_STARTRX = 1;
  for (int i = 0; i < n; ++i) {
    if (!until(&t->EVENTS_RXDREADY, 2000)) return -(0x200 + i);
    t->EVENTS_RXDREADY = 0;
    b[i] = (uint8_t)t->RXD;
    if (i == n - 2) t->SHORTS = TWI_SHORTS_BB_STOP_Msk;   /* after RXD: Renode stops at the read, the chip at the next byte */
    if (i < n - 1) t->TASKS_RESUME = 1;
  }
  return until(&t->EVENTS_STOPPED, 2000) ? n : -0x300;
}
static int twi_write(uint8_t addr, const uint8_t *b, int n) {
  NRF_TWI_Type *t = NRF_TWI0;
  t->ADDRESS = addr;
  t->EVENTS_TXDSENT = t->EVENTS_ERROR = t->EVENTS_STOPPED = 0;
  t->ERRORSRC = 7;
  t->SHORTS = 0;
  t->TASKS_STARTTX = 1;
  for (int i = 0; i < n; ++i) {
    t->EVENTS_TXDSENT = 0;
    t->TXD = b[i];
    if (!until(&t->EVENTS_TXDSENT, 2000) || t->EVENTS_ERROR) return twi_failed(t);
  }
  t->TASKS_STOP = 1;
  return until(&t->EVENTS_STOPPED, 2000) ? n : -0x300;
}
static volatile uint32_t twi_irqs;
void SPIM0_SPIS0_TWIM0_TWIS0_SPI0_TWI0_IRQHandler(void) {
  if (NRF_TWI0->EVENTS_TXDSENT) { NRF_TWI0->EVENTS_TXDSENT = 0; twi_irqs |= 1; }
  if (NRF_TWI0->EVENTS_ERROR) { NRF_TWI0->EVENTS_ERROR = 0; twi_irqs |= 2; }
  if (NRF_TWI0->EVENTS_STOPPED) { NRF_TWI0->EVENTS_STOPPED = 0; twi_irqs |= 4; }
}

/* --- TWIM and SPIM, the masters with DMA --- */
static uint8_t dma_tx[8], dma_rx[8];
static void twim_begin(uint8_t addr) {
  NRF_TWIM_Type *t = NRF_TWIM0;
  t->ENABLE = 0;
  t->PSEL.SDA = 26; t->PSEL.SCL = 27;
  t->FREQUENCY = TWIM_FREQUENCY_FREQUENCY_K400;
  t->ENABLE = TWIM_ENABLE_ENABLE_Enabled;
  t->ADDRESS = addr;
  t->SHORTS = 0;
  t->ERRORSRC = 7;
  t->EVENTS_STOPPED = t->EVENTS_ERROR = t->EVENTS_LASTTX = t->EVENTS_LASTRX = t->EVENTS_SUSPENDED = 0;
}
static int twim_read(uint8_t addr, uint8_t reg, int n) {
  NRF_TWIM_Type *t = NRF_TWIM0;
  twim_begin(addr);
  dma_tx[0] = reg;
  t->TXD.PTR = (uint32_t)dma_tx; t->TXD.MAXCNT = 1;
  t->RXD.PTR = (uint32_t)dma_rx; t->RXD.MAXCNT = (uint32_t)n;
  t->SHORTS = TWIM_SHORTS_LASTTX_STARTRX_Msk | TWIM_SHORTS_LASTRX_STOP_Msk;
  t->TASKS_STARTTX = 1;
  return until(&t->EVENTS_STOPPED, 3000) && t->RXD.AMOUNT == (uint32_t)n;
}
static int twim_write(uint8_t addr, const uint8_t *b, int n) {
  NRF_TWIM_Type *t = NRF_TWIM0;
  twim_begin(addr);
  t->TXD.PTR = (uint32_t)b; t->TXD.MAXCNT = (uint32_t)n;
  t->SHORTS = TWIM_SHORTS_LASTTX_STOP_Msk;
  t->TASKS_STARTTX = 1;
  return until(&t->EVENTS_STOPPED, 3000) && t->TXD.AMOUNT == (uint32_t)n;
}
static uint32_t twim_nack(void) {                /* 1 ERROR, 2 ANACK, 4 no STOPPED before the STOP task, 8 after it */
  NRF_TWIM_Type *t = NRF_TWIM0;
  twim_begin(0x50);
  t->TXD.PTR = (uint32_t)dma_tx; t->TXD.MAXCNT = 1;
  t->SHORTS = TWIM_SHORTS_LASTTX_STOP_Msk;
  t->TASKS_STARTTX = 1;
  uint32_t r = until(&t->EVENTS_ERROR, 1000) ? 1 : 0;
  if (t->ERRORSRC == TWIM_ERRORSRC_ANACK_Msk) r |= 2;
  if (!until(&t->EVENTS_STOPPED, 1000)) r |= 4;
  t->TASKS_STOP = 1;
  if (until(&t->EVENTS_STOPPED, 1000)) r |= 8;
  return r;
}
static uint32_t twim_suspend(void) {             /* write in two buffers with SUSPEND between them, one transfer */
  NRF_TWIM_Type *t = NRF_TWIM0;
  twim_begin(0x76);
  dma_tx[0] = 0xF5; dma_tx[1] = 0x40;
  t->TXD.PTR = (uint32_t)dma_tx; t->TXD.MAXCNT = 2;
  t->SHORTS = TWIM_SHORTS_LASTTX_SUSPEND_Msk;
  t->TASKS_STARTTX = 1;
  uint32_t r = until(&t->EVENTS_SUSPENDED, 1000) ? 1 : 0;
  t->TASKS_STOP = 1;                             /* "cannot get stopped while suspended" */
  if (!until(&t->EVENTS_STOPPED, 1000)) r |= 2;
  t->TASKS_RESUME = 1;
  if (until(&t->EVENTS_STOPPED, 1000)) r |= 4;
  return r;
}
static volatile uint32_t spim_irqs;
void SPIM2_SPIS2_SPI2_IRQHandler(void) { NRF_SPIM2->EVENTS_END = 0; (void)NRF_SPIM2->EVENTS_END; ++spim_irqs; }
static uint32_t spim(NRF_SPIM_Type *s, int cs, const uint8_t *from, int n, int irq) {
  s->PSEL.SCK = 14; s->PSEL.MOSI = 13; s->PSEL.MISO = 15;
  s->FREQUENCY = SPIM_FREQUENCY_FREQUENCY_M4;
  s->CONFIG = 0;
  s->ORC = 0;
  s->SHORTS = 0;
  s->ENABLE = SPIM_ENABLE_ENABLE_Enabled;
  memset(dma_rx, 0, sizeof dma_rx);
  s->TXD.PTR = (uint32_t)from; s->TXD.MAXCNT = 1;             /* the rest of the bytes is ORC */
  s->RXD.PTR = (uint32_t)dma_rx; s->RXD.MAXCNT = (uint32_t)n;
  s->EVENTS_END = 0;
  spim_irqs = 0;
  s->INTENCLR = 0xFFFFFFFF;
  if (irq) { s->INTENSET = SPIM_INTENSET_END_Msk; NVIC_EnableIRQ(SPIM2_SPIS2_SPI2_IRQn); }
  NRF_P0->OUTCLR = 1u << cs;
  s->TASKS_START = 1;
  const int ok = until(irq ? &spim_irqs : &s->EVENTS_END, 3000);
  NRF_P0->OUTSET = 1u << cs;
  s->ENABLE = 0;
  return ok && s->RXD.AMOUNT == (uint32_t)n ? (uint32_t)dma_rx[0] << 16 | (uint32_t)dma_rx[1] << 8 | dma_rx[2] : 0xFFFFFFFF;
}
static uint8_t spi_byte(NRF_SPI_Type *s, uint8_t v) {
  s->EVENTS_READY = 0;
  s->TXD = v;
  return until(&s->EVENTS_READY, 2000) ? (uint8_t)s->RXD : 0xFF;
}

void GPIOTE_IRQHandler(void) {
  if (NRF_GPIOTE->EVENTS_IN[0]) { NRF_GPIOTE->EVENTS_IN[0] = 0; ++edges; }
  if (NRF_GPIOTE->EVENTS_PORT) { NRF_GPIOTE->EVENTS_PORT = 0; ++port_events; }
  __DSB();
}

/* after a reset: what RESETREAS says (4 software, 2 watchdog, 0x10000 wake from System OFF by a pin) and what GPREGRET
 * kept (all but the watchdog keep it). The stage is in RAM section 5 of slave 8, LOST in section 4: only 5 is retained. */
#define STAGE (*(volatile uint32_t *)0x2003E000)
#define LOST (*(volatile uint32_t *)0x20030000)
#define MAGIC 0x5A5A0000u
static void after_reset(uint32_t reason) {
  const uint32_t stage = STAGE & 0xFFFF, kept = NRF_POWER->GPREGRET;
  NRF_POWER->GPREGRET = 0xA5;
  if (stage == 1) {
    result("reset_software", reason == 4, reason);
    result("gpregret_software", kept == 0xA5, kept);
    STAGE = MAGIC | 2;
    NRF_WDT->CRV = 3276;       /* 100 ms */
    NRF_WDT->RREN = 1;
    NRF_WDT->TASKS_START = 1;
    sleep_ticks(8192);
    say("reset_watchdog gap: no reset\n");
  }
  if (stage <= 2) {
    result("reset_watchdog", reason == 2, reason);
    result("gpregret_watchdog", kept == 0, kept);
    STAGE = MAGIC | 3;
    LOST = MAGIC;
    NRF_POWER->RAM[8].POWERSET = 1u << (16 + 5);
    NRF_P0->PIN_CNF[11] = 0xC | 3u << 16;
    say("system off\n");
    NRF_POWER->SYSTEMOFF = 1;
    for (const uint32_t t0 = us(); us() - t0 < 1000;) {}
    say("system_off gap: the CPU runs on\n");
  } else {
    result("wake_system_off", reason == 0x10000, reason);
    result("gpregret_off", kept == 0xA5, kept);
    result("ram_off", LOST != MAGIC, LOST);
  }
  STAGE = 0;
  say("end\n");
  for (;;) __WFI();
}

int main(void) {
  NRF_P0->PIN_CNF[6] = 1;
  NRF_UART0->PSEL.TXD = 6;
  NRF_UART0->BAUDRATE = UART_BAUDRATE_BAUDRATE_Baud115200;
  NRF_UART0->ENABLE = UART_ENABLE_ENABLE_Enabled;
  NRF_UART0->TASKS_STARTTX = 1;
  say("nrf52840 up\n");
  const uint32_t reason = NRF_POWER->RESETREAS;
  NRF_POWER->RESETREAS = reason;

  NRF_TIMER1->BITMODE = TIMER_BITMODE_BITMODE_32Bit;
  NRF_TIMER1->PRESCALER = 4;   /* 1 MHz */
  NRF_TIMER1->TASKS_START = 1;
  NRF_CLOCK->LFCLKSRC = CLOCK_LFCLKSRC_SRC_RC;
  NRF_CLOCK->EVENTS_LFCLKSTARTED = 0;
  NRF_CLOCK->TASKS_LFCLKSTART = 1;
  result("lfclk", until(&NRF_CLOCK->EVENTS_LFCLKSTARTED, 2000), 0);
  NRF_RTC1->PRESCALER = 0;
  NRF_RTC1->INTENSET = RTC_INTENSET_COMPARE0_Msk;
  NVIC_EnableIRQ(RTC1_IRQn);
  NRF_RTC1->TASKS_START = 1;
  if ((STAGE & 0xFFFF0000u) == MAGIC) after_reset(reason);
  uint32_t t0 = us();
  sleep_ticks(3277);           /* 100.006 ms */
  const uint32_t slept = us() - t0;
  result("sleep_rtc_us", slept > 99000 && slept < 101000, slept);

  /* memory the chip has and the simulation may not */
  result("ficr_deviceid", NRF_FICR->INFO.PART == 0x52840, NRF_FICR->INFO.PART);
  volatile uint32_t *page = (volatile uint32_t *)0xFE000;
  NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Wen;
  page[1] = 0x12345678;
  NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Een;
  t0 = us();
  NRF_NVMC->ERASEPAGE = (uint32_t)page;
  const int ready = until((volatile uint32_t *)&NRF_NVMC->READY, 200000);
  t0 = us() - t0;              /* 85 ms */
  NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Wen;
  page[0] = 0x5A5A1234;
  NRF_NVMC->CONFIG = 0;
  result("nvmc_erase", ready && page[1] == 0xFFFFFFFF && page[0] == 0x5A5A1234, page[1]);
  result("nvmc_time_us", t0 >= 85000 && t0 < 86000, t0);

  /* I2C */
  NRF_P0->PIN_CNF[26] = NRF_P0->PIN_CNF[27] = 0xC | 6u << 8;   /* pull-up, S0D1 */
  NRF_TWI0->PSEL.SDA = 26; NRF_TWI0->PSEL.SCL = 27;
  NRF_TWI0->FREQUENCY = TWI_FREQUENCY_FREQUENCY_K400;
  NRF_TWI0->ENABLE = TWI_ENABLE_ENABLE_Enabled;
  uint8_t b[8] = {0};
  int r = twi_read(0x76, 0xD0, b, 1);
  result("twi_read1", r == 1 && b[0] == 0x60, r == 1 ? b[0] : (uint32_t)r);
  uint8_t cal[6];
  r = twi_read(0x76, 0x88, cal, 6);
  result("twi_read6", r == 6, (uint32_t)cal[0] << 24 | (uint32_t)cal[1] << 16 | (uint32_t)cal[4] << 8 | cal[5]);
  const uint8_t w[2] = {0xF5, 0xA0};
  r = twi_write(0x76, w, 2);
  int r2 = twi_read(0x76, 0xF5, b, 1);
  result("twi_write", r == 2 && r2 == 1 && b[0] == 0xA0, b[0]);
  r = twi_read(0x50, 0, b, 1);
  result("twi_nack", r == -(0x100 | TWI_ERRORSRC_ANACK_Msk), (uint32_t)-r);
  r = twi_read(0x76, 0xD0, b, 1);
  result("twi_after_nack", r == 1 && b[0] == 0x60, r == 1 ? b[0] : (uint32_t)r);
  NRF_TWI0->EVENTS_TXDSENT = NRF_TWI0->EVENTS_ERROR = NRF_TWI0->EVENTS_STOPPED = 0;
  NRF_TWI0->INTENSET = TWI_INTENSET_TXDSENT_Msk | TWI_INTENSET_ERROR_Msk | TWI_INTENSET_STOPPED_Msk;
  NVIC_EnableIRQ(SPIM0_SPIS0_TWIM0_TWIS0_SPI0_TWI0_IRQn);
  NRF_TWI0->ADDRESS = 0x76;
  NRF_TWI0->SHORTS = 0;
  NRF_TWI0->TASKS_STARTTX = 1; NRF_TWI0->TXD = 0xD0;
  until(&twi_irqs, 2000);
  NRF_TWI0->TASKS_STOP = 1;
  for (t0 = us(); us() - t0 < 2000 && !(twi_irqs & 4);) {}
  result("twi_irq", twi_irqs == 5, twi_irqs);
  NRF_TWI0->INTENCLR = 0xFFFFFFFF;
  t0 = us();
  twi_read(0x76, 0x88, cal, 6);
  t0 = us() - t0;              /* 9 clocks x (address, register, address, 6 data) + starts: 207 us at 400 kHz */
  result("twi_time_us", t0 > 205 && t0 < 260, t0);
  NRF_TWI0->SHORTS = 0;
  NVIC_DisableIRQ(SPIM0_SPIS0_TWIM0_TWIS0_SPI0_TWI0_IRQn);

  /* the same unit as TWIM */
  result("twim_dma", twim_read(0x76, 0xD0, 1) && dma_rx[0] == 0x60, dma_rx[0]);
  t0 = us();
  const int six = twim_read(0x76, 0x88, 6);
  t0 = us() - t0;
  result("twim_read6", six && !memcmp(dma_rx, cal, 6), (uint32_t)dma_rx[0] << 24 | (uint32_t)dma_rx[1] << 16 | (uint32_t)dma_rx[4] << 8 | dma_rx[5]);
  result("twim_time_us", t0 > 205 && t0 < 260, t0);
  dma_tx[0] = 0xF5; dma_tx[1] = 0x20;
  const int wrote = twim_write(0x76, dma_tx, 2);
  result("twim_write", wrote && twim_read(0x76, 0xF5, 1) && dma_rx[0] == 0x20, dma_rx[0]);
  uint32_t v = twim_nack();
  result("twim_nack", v == 15, v);
  v = twim_suspend();
  result("twim_suspend", v == 7 && twim_read(0x76, 0xF5, 1) && dma_rx[0] == 0x40, v);
  NRF_TWI0->EVENTS_TXDSENT = NRF_TWI0->EVENTS_ERROR = 0;     /* the handler looks at the TWI's events too */
  NRF_TWIM0->EVENTS_STOPPED = 0;
  (void)NRF_TWIM0->EVENTS_STOPPED;
  NVIC_ClearPendingIRQ(SPIM0_SPIS0_TWIM0_TWIS0_SPI0_TWI0_IRQn);
  twi_irqs = 0;
  NRF_TWIM0->INTENSET = TWIM_INTENSET_STOPPED_Msk;
  NVIC_EnableIRQ(SPIM0_SPIS0_TWIM0_TWIS0_SPI0_TWI0_IRQn);
  twim_read(0x76, 0xD0, 1);    /* STOPPED is cleared by the interrupt */
  result("twim_irq", twi_irqs == 4 && dma_rx[0] == 0x60, twi_irqs);
  NRF_TWIM0->INTENCLR = 0xFFFFFFFF;
  static const uint8_t in_flash[2] = {0xF5, 0x60};
  twim_write(0x76, in_flash, 2);                     /* EasyDMA does not reach the flash: the register keeps 40h */
  result("dma_flash", twim_read(0x76, 0xF5, 1) && dma_rx[0] == 0x40, dma_rx[0]);
  NRF_TWIM0->ENABLE = 0;

  /* SPI: an MFRC522 answers a read of register 37h (EEh) with its version 92h */
  const uint32_t selects = 1u << 16 | 1u << 18 | 1u << 20 | 1u << 22;
  NRF_P0->OUTSET = selects;
  NRF_P0->DIRSET = selects | 1u << 13 | 1u << 14;
  dma_tx[0] = 0xEE;
  v = spim(NRF_SPIM2, 16, dma_tx, 2, 0);
  result("spim_dma", (v >> 8 & 0xFF) == 0x92, v);
  v = spim(NRF_SPIM2, 16, dma_tx, 2, 1);
  result("spim_irq", (v >> 8 & 0xFF) == 0x92 && spim_irqs == 1, spim_irqs);
  v = spim(NRF_SPIM0, 18, dma_tx, 2, 0);             /* the unit that was the I2C master */
  result("spim0_dma", (v >> 8 & 0xFF) == 0x92, v);
  v = spim(NRF_SPIM1, 20, dma_tx, 2, 0);
  result("spim1_dma", (v >> 8 & 0xFF) == 0x92, v);
  v = spim(NRF_SPIM3, 22, dma_tx, 2, 0);
  result("spim3_dma", (v >> 8 & 0xFF) == 0x92, v);
  NRF_SPIM2->FREQUENCY = SPIM_FREQUENCY_FREQUENCY_K125;
  NRF_SPIM2->ENABLE = SPIM_ENABLE_ENABLE_Enabled;
  NRF_SPIM2->INTENCLR = 0xFFFFFFFF;
  NRF_SPIM2->TXD.MAXCNT = 8;
  NRF_SPIM2->EVENTS_END = 0;
  t0 = us();
  NRF_SPIM2->TASKS_START = 1;
  until(&NRF_SPIM2->EVENTS_END, 3000);
  t0 = us() - t0;              /* no chip select; 64 clocks of 8 us = 512 us */
  result("spim_time_us", t0 >= 512 && t0 < 540, t0);
  NRF_SPIM2->ENABLE = 0;
  NRF_SPI1->PSEL.SCK = 14; NRF_SPI1->PSEL.MOSI = 13; NRF_SPI1->PSEL.MISO = 15;
  NRF_SPI1->FREQUENCY = SPI_FREQUENCY_FREQUENCY_M4;
  NRF_SPI1->CONFIG = 0;
  NRF_SPI1->ENABLE = SPI_ENABLE_ENABLE_Enabled;
  NRF_P0->OUTCLR = 1u << 20;
  spi_byte(NRF_SPI1, 0xEE);
  v = spi_byte(NRF_SPI1, 0);
  NRF_P0->OUTSET = 1u << 20;
  result("spi1_nodma", v == 0x92, v);
  NRF_SPI1->ENABLE = 0;

  /* the UART with DMA */
  static const char dma_line[] = "x";
  NRF_UARTE1->PSEL.TXD = 8;
  NRF_UARTE1->ENABLE = UARTE_ENABLE_ENABLE_Enabled;
  NRF_UARTE1->TXD.PTR = (uint32_t)dma_line; NRF_UARTE1->TXD.MAXCNT = 1;   /* in flash: a real chip needs RAM */
  memcpy(dma_tx, dma_line, 1);
  NRF_UARTE1->TXD.PTR = (uint32_t)dma_tx;
  NRF_UARTE1->EVENTS_ENDTX = 0;
  NRF_UARTE1->TASKS_STARTTX = 1;
  result("uarte_dma", until(&NRF_UARTE1->EVENTS_ENDTX, 3000), NRF_UARTE1->TXD.AMOUNT);

  /* analogue, PWM, temperature, QSPI, watchdog */
  static volatile int16_t sample[2] = {-1, -1};     /* the scenario puts 1.00 V on AIN0, 0.25 V on AIN1 */
  NRF_SAADC->ENABLE = 1;
  NRF_SAADC->TASKS_CALIBRATEOFFSET = 1;
  result("saadc_calibrate", until(&NRF_SAADC->EVENTS_CALIBRATEDONE, 3000), 0);
  NRF_SAADC->RESOLUTION = SAADC_RESOLUTION_VAL_12bit;
  NRF_SAADC->CH[0].PSELP = SAADC_CH_PSELP_PSELP_AnalogInput0;    /* reset values: gain 1/6, 0.6 V, tACQ 10 us */
  NRF_SAADC->RESULT.PTR = (uint32_t)sample; NRF_SAADC->RESULT.MAXCNT = 1;
  NRF_SAADC->TASKS_START = 1;
  t0 = us();
  NRF_SAADC->TASKS_SAMPLE = 1;
  int end = until(&NRF_SAADC->EVENTS_END, 3000);
  t0 = us() - t0;
  result("saadc", end && sample[0] == 4096 * 100 / 360, (uint32_t)sample[0]);
  result("saadc_time_us", t0 >= 12 && t0 < 25, t0);              /* tACQ + tCONV */
  NRF_SAADC->CH[1].PSELP = SAADC_CH_PSELP_PSELP_AnalogInput1;
  NRF_SAADC->CH[1].CONFIG = 2u << 8 | 1u << 12 | 2u << 16;       /* VDD / 4 and gain 1/4: full scale is VDD */
  NRF_SAADC->CH[0].LIMIT = 1000u << 16;
  NRF_SAADC->CH[1].LIMIT = 1000u << 16;
  NRF_SAADC->EVENTS_END = NRF_SAADC->EVENTS_CH[0].LIMITH = NRF_SAADC->EVENTS_CH[1].LIMITH = 0;
  NRF_SAADC->RESULT.MAXCNT = 2;
  NRF_SAADC->TASKS_START = 1; NRF_SAADC->TASKS_SAMPLE = 1;
  end = until(&NRF_SAADC->EVENTS_END, 3000);
  result("saadc_scan", end && sample[0] == 1137 && sample[1] == 4096 * 25 / 330 && NRF_SAADC->RESULT.AMOUNT == 2,
         (uint32_t)sample[0] << 16 | (uint16_t)sample[1]);
  result("saadc_limit", NRF_SAADC->EVENTS_CH[0].LIMITH && !NRF_SAADC->EVENTS_CH[1].LIMITH, 0);
  NRF_SAADC->CH[1].PSELP = 0;
  NRF_SAADC->CH[0].PSELN = SAADC_CH_PSELP_PSELP_AnalogInput1;    /* AIN0 - AIN1, 4 samples in one burst */
  NRF_SAADC->CH[0].CONFIG = 2u << 16 | 1u << 20 | 1u << 24;
  NRF_SAADC->OVERSAMPLE = 2;
  NRF_SAADC->RESULT.MAXCNT = 1;
  NRF_SAADC->EVENTS_END = 0;
  NRF_SAADC->TASKS_START = 1;
  t0 = us();
  NRF_SAADC->TASKS_SAMPLE = 1;
  end = until(&NRF_SAADC->EVENTS_END, 3000);
  t0 = us() - t0;
  result("saadc_diff_burst", end && sample[0] == 2048 * 75 / 360 && t0 >= 48 && t0 < 60, t0 << 16 | (uint16_t)sample[0]);
  NRF_SAADC->TASKS_STOP = 1;
  result("saadc_stop", until(&NRF_SAADC->EVENTS_STOPPED, 100), 0);
  NRF_SAADC->ENABLE = 0;

  static uint16_t duty[3] = {0x8000 | 250, 0x8000 | 500, 0x8000 | 1000};
  NRF_P0->OUTCLR = 1u << 17; NRF_P0->DIRSET = 1u << 17;
  NRF_PWM0->PSEL.OUT[0] = 17;
  NRF_PWM0->ENABLE = 1;
  NRF_PWM0->PRESCALER = 4; NRF_PWM0->COUNTERTOP = 1000;          /* 1 MHz: periods of 1 ms */
  NRF_PWM0->SEQ[0].PTR = (uint32_t)duty; NRF_PWM0->SEQ[0].CNT = 3; NRF_PWM0->SEQ[0].REFRESH = 1;
  t0 = us();
  NRF_PWM0->TASKS_SEQSTART[0] = 1;
  end = until(&NRF_PWM0->EVENTS_SEQSTARTED[0], 100);
  const uint32_t high = NRF_P0->OUT >> 17 & 1;
  while (us() - t0 < 400) {}
  result("pwm", end && high && !(NRF_P0->OUT >> 17 & 1), high);  /* 250 us high, then low */
  end = until(&NRF_PWM0->EVENTS_SEQEND[0], 9000);
  t0 = us() - t0;
  result("pwm_sequence_us", end && t0 >= 4000 && t0 < 4030, t0); /* the third value starts after 2 x 2 periods */
  NRF_PWM0->TASKS_STOP = 1;
  end = until(&NRF_PWM0->EVENTS_STOPPED, 3000);
  result("pwm_stop", end && !(NRF_P0->OUT >> 17 & 1), 0);        /* back to the level of OUT */
  NRF_PWM0->SEQ[0].CNT = 1; NRF_PWM0->SEQ[0].REFRESH = 0;
  NRF_PWM0->SEQ[1].PTR = (uint32_t)&duty[1]; NRF_PWM0->SEQ[1].CNT = 1; NRF_PWM0->SEQ[1].REFRESH = 0;
  NRF_PWM0->LOOP = 2; NRF_PWM0->SHORTS = 1u << 4;                /* two rounds, then stop */
  NRF_PWM0->EVENTS_STOPPED = 0;
  t0 = us();
  NRF_PWM0->TASKS_SEQSTART[0] = 1;
  end = until(&NRF_PWM0->EVENTS_LOOPSDONE, 9000);
  t0 = us() - t0;
  result("pwm_loop_us", end && t0 >= 4000 && t0 < 4030 && until(&NRF_PWM0->EVENTS_STOPPED, 3000), t0);
  NRF_PWM0->ENABLE = 0;
  NRF_TEMP->TASKS_START = 1;
  result("temp", until(&NRF_TEMP->EVENTS_DATARDY, 3000), (uint32_t)NRF_TEMP->TEMP);
  NRF_QSPI->ENABLE = 1;
  NRF_QSPI->TASKS_ACTIVATE = 1;
  result("qspi", until(&NRF_QSPI->EVENTS_READY, 3000), 0);
  NRF_QSPI->ENABLE = 0;

  /* pins: read back, both ports, edge interrupt, level sense */
  NRF_P1->DIRSET = 1u << 2; NRF_P1->OUTSET = 1u << 2;
  const uint32_t up = NRF_P1->OUT >> 2 & 1;
  NRF_P1->OUTCLR = 1u << 2;
  result("gpio_p1", up == 1 && !(NRF_P1->OUT >> 2 & 1), up);
  NRF_P0->PIN_CNF[12] = 0xC;                        /* input, pull-up, nothing connected */
  result("pull_up", NRF_P0->IN >> 12 & 1, NRF_P0->IN >> 12 & 1);
  NRF_P0->PIN_CNF[11] = 0xC;
  NRF_GPIOTE->CONFIG[0] = 1 | 11u << 8 | 2u << 16;   /* event, P0.11, falling */
  NRF_GPIOTE->EVENTS_IN[0] = 0;
  NRF_GPIOTE->EVENTS_PORT = 0;
  NRF_GPIOTE->INTENSET = 1;
  NVIC_EnableIRQ(GPIOTE_IRQn);
  say("press 1\n");
  for (t0 = us(); us() - t0 < 500000 && !edges;) sleep_ticks(33);
  result("gpiote_first_edge", edges == 1, edges);
  for (t0 = us(); us() - t0 < 500000 && !(NRF_P0->IN >> 11 & 1);) sleep_ticks(33);
  edges = 0;
  say("press 2\n");
  for (t0 = us(); us() - t0 < 500000 && !edges;) sleep_ticks(33);
  result("gpiote_edge", edges == 1, edges);
  for (t0 = us(); us() - t0 < 500000 && !(NRF_P0->IN >> 11 & 1);) sleep_ticks(33);
  NRF_GPIOTE->INTENCLR = 1;
  NRF_GPIOTE->CONFIG[0] = 0;
  NRF_GPIOTE->EVENTS_PORT = 0;
  NRF_P0->PIN_CNF[11] = 0xC | 3u << 16;              /* sense low: PORT event */
  NRF_GPIOTE->INTENSET = 1u << 31;
  port_events = 0;
  say("press 3\n");
  for (t0 = us(); us() - t0 < 500000 && !port_events;) sleep_ticks(33);
  result("gpiote_port", port_events >= 1, port_events);
  NRF_GPIOTE->INTENCLR = 1u << 31;

  /* resets */
  NRF_POWER->GPREGRET = 0xA5;
  result("gpregret", NRF_POWER->GPREGRET == 0xA5, NRF_POWER->GPREGRET);
  STAGE = MAGIC | 1;
  say("software reset\n");
  NVIC_SystemReset();
}
