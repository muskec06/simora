/* Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
 * Simora 6/05a: what of the nRF52840 works in Renode. Registers only, sequences from the nRF52840 Product Specification
 * (v1.7); every wait has an end, so a missing peripheral prints "gap" instead of hanging. One line per check:
 * "<name> ok ..." or "<name> gap ...". P0.26 SDA, P0.27 SCL; P0.13 MOSI, P0.14 SCK, P0.15 MISO, P0.16 CS; P0.11 input. */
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
static int twi_read(uint8_t addr, uint8_t reg, uint8_t *b, int n) {
  NRF_TWI_Type *t = NRF_TWI0;
  t->ADDRESS = addr;
  t->EVENTS_TXDSENT = t->EVENTS_RXDREADY = t->EVENTS_ERROR = t->EVENTS_STOPPED = 0;
  t->ERRORSRC = 7;
  t->SHORTS = 0;
  t->TASKS_STARTTX = 1;
  t->TXD = reg;
  if (!until(&t->EVENTS_TXDSENT, 2000) || t->EVENTS_ERROR) { t->TASKS_STOP = 1; return -(int)(0x100 | t->ERRORSRC); }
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
    if (!until(&t->EVENTS_TXDSENT, 2000) || t->EVENTS_ERROR) { t->TASKS_STOP = 1; return -(int)(0x100 | t->ERRORSRC); }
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
static int twim_read(uint8_t addr, uint8_t reg, int n) {
  NRF_TWIM_Type *t = NRF_TWIM1;
  t->PSEL.SDA = 26; t->PSEL.SCL = 27;
  t->FREQUENCY = TWIM_FREQUENCY_FREQUENCY_K400;
  t->ENABLE = TWIM_ENABLE_ENABLE_Enabled;
  t->ADDRESS = addr;
  dma_tx[0] = reg;
  t->TXD.PTR = (uint32_t)dma_tx; t->TXD.MAXCNT = 1;
  t->RXD.PTR = (uint32_t)dma_rx; t->RXD.MAXCNT = (uint32_t)n;
  t->SHORTS = TWIM_SHORTS_LASTTX_STARTRX_Msk | TWIM_SHORTS_LASTRX_STOP_Msk;
  t->EVENTS_STOPPED = t->EVENTS_ERROR = 0;
  t->TASKS_STARTTX = 1;
  return until(&t->EVENTS_STOPPED, 3000) && t->RXD.AMOUNT == (uint32_t)n;
}
static volatile uint32_t spim_irqs;
void SPIM2_SPIS2_SPI2_IRQHandler(void) { NRF_SPIM2->EVENTS_END = 0; (void)NRF_SPIM2->EVENTS_END; ++spim_irqs; }
static uint32_t spim(uint32_t first, int n, int irq) {
  NRF_SPIM_Type *s = NRF_SPIM2;
  s->PSEL.SCK = 14; s->PSEL.MOSI = 13; s->PSEL.MISO = 15;
  s->FREQUENCY = SPIM_FREQUENCY_FREQUENCY_M4;
  s->CONFIG = 0;
  s->ENABLE = SPIM_ENABLE_ENABLE_Enabled;
  memset(dma_tx, 0, sizeof dma_tx); memset(dma_rx, 0, sizeof dma_rx);
  dma_tx[0] = (uint8_t)first;
  s->TXD.PTR = (uint32_t)dma_tx; s->TXD.MAXCNT = (uint32_t)n;
  s->RXD.PTR = (uint32_t)dma_rx; s->RXD.MAXCNT = (uint32_t)n;
  s->EVENTS_END = 0;
  spim_irqs = 0;
  s->INTENCLR = 0xFFFFFFFF;
  if (irq) { s->INTENSET = SPIM_INTENSET_END_Msk; NVIC_EnableIRQ(SPIM2_SPIS2_SPI2_IRQn); }
  NRF_P0->OUTCLR = 1u << 16;
  s->TASKS_START = 1;
  const int ok = until(irq ? &spim_irqs : &s->EVENTS_END, 3000);
  NRF_P0->OUTSET = 1u << 16;
  return ok ? (uint32_t)dma_rx[0] << 16 | (uint32_t)dma_rx[1] << 8 | dma_rx[2] : 0xFFFFFFFF;
}

void GPIOTE_IRQHandler(void) {
  if (NRF_GPIOTE->EVENTS_IN[0]) { NRF_GPIOTE->EVENTS_IN[0] = 0; ++edges; }
  if (NRF_GPIOTE->EVENTS_PORT) { NRF_GPIOTE->EVENTS_PORT = 0; ++port_events; }
  __DSB();
}

/* after a reset: what RESETREAS says (0 on power up; 4 software, 2 watchdog, 0x10000 wake from System OFF by a pin) */
#define STAGE (*(volatile uint32_t *)0x2003E000)
#define MAGIC 0x5A5A0000u
static void after_reset(uint32_t reason) {
  const uint32_t stage = STAGE & 0xFFFF;
  if (stage == 1) {
    result("reset_software", reason == 4, reason);
    STAGE = MAGIC | 2;
    NRF_WDT->CRV = 3276;       /* 100 ms */
    NRF_WDT->RREN = 1;
    NRF_WDT->TASKS_START = 1;
    sleep_ticks(8192);
    say("reset_watchdog gap: no reset\n");
  }
  if (stage <= 2) {
    result("reset_watchdog", reason == 2, reason);
    STAGE = MAGIC | 3;
    NRF_P0->PIN_CNF[11] = 0xC | 3u << 16;
    say("system off\n");
    NRF_POWER->SYSTEMOFF = 1;
    for (const uint32_t t0 = us(); us() - t0 < 1000;) {}
    say("system_off gap: the CPU runs on\n");
  } else {
    result("wake_system_off", reason == 0x10000, reason);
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
  uint32_t *page = (uint32_t *)0xFE000;
  NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Een;
  NRF_NVMC->ERASEPAGE = (uint32_t)page;
  const int ready = until((volatile uint32_t *)&NRF_NVMC->READY, 3000);
  NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Wen;
  page[0] = 0x5A5A1234;
  NRF_NVMC->CONFIG = 0;
  result("nvmc_erase", ready && page[1] == 0xFFFFFFFF && page[0] == 0x5A5A1234, page[1]);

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
  result("twi_time_us", t0 > 190, t0);
  result("twim_dma", twim_read(0x76, 0xD0, 1) && dma_rx[0] == 0x60, dma_rx[0]);

  /* SPI: an MFRC522 answers a read of register 37h (EEh) with its version 92h */
  NRF_P0->OUTSET = 1u << 16;
  NRF_P0->DIRSET = 1u << 16 | 1u << 13 | 1u << 14;
  uint32_t v = spim(0xEE, 2, 0);
  result("spim_dma", (v >> 8 & 0xFF) == 0x92, v);
  v = spim(0xEE, 2, 1);
  result("spim_irq", (v >> 8 & 0xFF) == 0x92 && spim_irqs == 1, spim_irqs);
  NRF_SPI1->PSEL.SCK = 14; NRF_SPI1->PSEL.MOSI = 13; NRF_SPI1->PSEL.MISO = 15;
  NRF_TWIM1->ENABLE = 0;
  NRF_SPI1->ENABLE = SPI_ENABLE_ENABLE_Enabled;
  NRF_SPI1->EVENTS_READY = 0;
  NRF_SPI1->TXD = 0x55;
  result("spi1_nodma", until(&NRF_SPI1->EVENTS_READY, 2000), 0);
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
  static volatile int16_t sample = -1;
  NRF_SAADC->RESOLUTION = SAADC_RESOLUTION_VAL_12bit;
  NRF_SAADC->CH[0].PSELP = SAADC_CH_PSELP_PSELP_AnalogInput0;
  NRF_SAADC->RESULT.PTR = (uint32_t)&sample; NRF_SAADC->RESULT.MAXCNT = 1;
  NRF_SAADC->ENABLE = 1;
  NRF_SAADC->TASKS_START = 1;
  NRF_SAADC->TASKS_SAMPLE = 1;
  result("saadc", until(&NRF_SAADC->EVENTS_END, 3000), (uint32_t)sample);
  static uint16_t duty[1] = {500};
  NRF_PWM0->PSEL.OUT[0] = 17;
  NRF_PWM0->ENABLE = 1;
  NRF_PWM0->COUNTERTOP = 1000;
  NRF_PWM0->SEQ[0].PTR = (uint32_t)duty; NRF_PWM0->SEQ[0].CNT = 1;
  NRF_PWM0->TASKS_SEQSTART[0] = 1;
  result("pwm", until(&NRF_PWM0->EVENTS_SEQSTARTED[0], 3000), 0);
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

  /* resets: GPREGRET survives them all on the chip; the stage is in RAM, which the reset keeps too */
  NRF_POWER->GPREGRET = 1;
  result("gpregret", NRF_POWER->GPREGRET == 1, NRF_POWER->GPREGRET);
  STAGE = MAGIC | 1;
  say("software reset\n");
  NVIC_SystemReset();
}
