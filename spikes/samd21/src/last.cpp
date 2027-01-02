// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// What lasts on a SAM D21: records in its own flash (one page each, eight rows in a ring), the cause of a reset, the watchdog, STANDBY with the RTC and with a pin, and the
// brown-out detector, by registers. Keys on the serial line: w hang (the watchdog ends it), r software reset, z STANDBY for 1 s, p STANDBY until D2 falls, s save for ever,
// b tell when VDD is below 2.77 V, B be reset there, t what the clocks say.
#include <Arduino.h>

static const uint32_t STORE = 0x3E000, PAGE = 64, ROW = 256, PAGES = 32;
struct Record {
  uint32_t seq, value, check, rest[13];
};
static uint32_t seq, value, place;
static uint32_t sum(uint32_t a, uint32_t b) { return (a * 2654435761u ^ b) + 0x5AFE; }

static void find() {
  int found = -1;
  for (uint32_t i = 0; i < PAGES; i++) {
    const Record *r = (const Record *)(STORE + i * PAGE);
    if (r->seq == 0xFFFFFFFF || r->check != sum(r->seq, r->value) || (found >= 0 && r->seq <= seq)) continue;
    found = i, seq = r->seq, value = r->value;
  }
  place = found + 1;
}

static void command(uint32_t cmd) {
  NVMCTRL->CTRLA.reg = NVMCTRL_CTRLA_CMDEX_KEY | cmd;
  while (!NVMCTRL->INTFLAG.bit.READY) {}
}

static void save(uint32_t v) {
  const uint32_t at = STORE + place % PAGES * PAGE;
  value = v;
  seq++;
  NVMCTRL->CTRLB.bit.MANW = 1;
  if (at % ROW == 0) {
    NVMCTRL->ADDR.reg = at / 2;
    command(NVMCTRL_CTRLA_CMD_ER);
  }
  command(NVMCTRL_CTRLA_CMD_PBC);
  volatile uint32_t *to = (volatile uint32_t *)at;
  to[0] = seq, to[1] = value, to[2] = sum(seq, value);
  NVMCTRL->ADDR.reg = at / 2;
  command(NVMCTRL_CTRLA_CMD_WP);
  place = place % PAGES + 1;
}

static void clock(uint32_t id, uint32_t gen) {
  GCLK->CLKCTRL.reg = GCLK_CLKCTRL_CLKEN | GCLK_CLKCTRL_GEN(gen) | GCLK_CLKCTRL_ID(id);
  while (GCLK->STATUS.bit.SYNCBUSY) {}
}

static void rtc_begin() {   // 1024 Hz from the 32.768 kHz crystal, which runs in STANDBY: the core has set up XOSC32K, here it stays on
  SYSCTRL->XOSC32K.bit.RUNSTDBY = 1;
  GCLK->GENDIV.reg = GCLK_GENDIV_ID(4) | GCLK_GENDIV_DIV(4);
  GCLK->GENCTRL.reg = GCLK_GENCTRL_ID(4) | GCLK_GENCTRL_SRC_XOSC32K | GCLK_GENCTRL_GENEN | GCLK_GENCTRL_DIVSEL | GCLK_GENCTRL_RUNSTDBY;
  while (GCLK->STATUS.bit.SYNCBUSY) {}
  clock(GCM_RTC, 4);
  PM->APBAMASK.reg |= PM_APBAMASK_RTC;
  RTC->MODE0.CTRL.reg = RTC_MODE0_CTRL_SWRST;
  while (RTC->MODE0.STATUS.bit.SYNCBUSY || RTC->MODE0.CTRL.bit.SWRST) {}
  RTC->MODE0.CTRL.reg = RTC_MODE0_CTRL_MODE_COUNT32;
  RTC->MODE0.READREQ.reg = RTC_READREQ_RCONT | RTC_READREQ_ADDR(0x10);
  RTC->MODE0.INTENSET.reg = RTC_MODE0_INTENSET_CMP0;
  NVIC_EnableIRQ(RTC_IRQn);
  RTC->MODE0.CTRL.reg |= RTC_MODE0_CTRL_ENABLE;
  while (RTC->MODE0.STATUS.bit.SYNCBUSY) {}
}

static uint32_t rtc() {
  while (RTC->MODE0.STATUS.bit.SYNCBUSY) {}
  return RTC->MODE0.COUNT.reg;
}

static volatile bool alarm, button;
void RTC_Handler() {
  RTC->MODE0.INTFLAG.reg = RTC_MODE0_INTFLAG_CMP0;
  alarm = true;
}
static void pressed() { button = true; }

static void standby(const char *how) {
  Serial.flush();
  const uint32_t from = rtc(), ms = millis();
  alarm = button = false;
  SCB->SCR |= SCB_SCR_SLEEPDEEP_Msk;
  SysTick->CTRL &= ~SysTick_CTRL_TICKINT_Msk;
  __DSB();
  __WFI();
  SysTick->CTRL |= SysTick_CTRL_TICKINT_Msk;
  SCB->SCR &= ~SCB_SCR_SLEEPDEEP_Msk;
  Serial.print(alarm ? "WOKE by the RTC" : button ? "WOKE by D2" : "WOKE by something");
  Serial.print(how);
  Serial.print((rtc() - from) * 1000 / 1024);
  Serial.print(" ms, millis went on by ");
  Serial.println(millis() - ms);
}

static void watchdog(uint32_t period) {   // 1024 Hz / 256 * 2^n
  GCLK->GENDIV.reg = GCLK_GENDIV_ID(5) | GCLK_GENDIV_DIV(4);
  GCLK->GENCTRL.reg = GCLK_GENCTRL_ID(5) | GCLK_GENCTRL_SRC_OSCULP32K | GCLK_GENCTRL_GENEN | GCLK_GENCTRL_DIVSEL;
  while (GCLK->STATUS.bit.SYNCBUSY) {}
  clock(GCM_WDT, 5);
  WDT->CONFIG.reg = period;
  while (WDT->STATUS.bit.SYNCBUSY) {}
  WDT->CTRL.reg = WDT_CTRL_ENABLE;
  while (WDT->STATUS.bit.SYNCBUSY) {}
}

void SYSCTRL_Handler() {
  SYSCTRL->INTFLAG.reg = SYSCTRL_INTFLAG_BOD33DET;
  save(millis() / 10);
  Serial.println("LOW, saved");
}

static void detector(uint32_t action) {   // level 39: 1.437 V + 39 * 34 mV
  SYSCTRL->BOD33.reg = SYSCTRL_BOD33_LEVEL(39) | action | SYSCTRL_BOD33_HYST;
  SYSCTRL->INTFLAG.reg = SYSCTRL_INTFLAG_BOD33DET;
  SYSCTRL->INTENSET.reg = SYSCTRL_INTENSET_BOD33DET;
  NVIC_EnableIRQ(SYSCTRL_IRQn);
  SYSCTRL->BOD33.reg |= SYSCTRL_BOD33_ENABLE;
  while (!SYSCTRL->PCLKSR.bit.B33SRDY) {}
}

void setup() {
  Serial.begin(115200);
  const uint32_t cause = PM->RCAUSE.reg;
  find();
  Serial.print("START by ");
  Serial.print(cause & PM_RCAUSE_POR ? "power" : cause & PM_RCAUSE_WDT ? "watchdog" : cause & PM_RCAUSE_SYST ? "software" : cause & PM_RCAUSE_BOD33 ? "BOD33" : "pin");
  Serial.print(", last ");
  Serial.println(value);
  rtc_begin();
  pinMode(2, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(2), pressed, FALLING);
}

void loop() {
  static bool saving;
  if (saving) {
    save(value + 1);
    if (value % 100 == 0) {
      Serial.print("SAVED ");
      Serial.println(value);
    }
  }
  switch (Serial.read()) {
  case 's': saving = true; break;
  case 'r': NVIC_SystemReset(); break;
  case 'w':
    watchdog(WDT_CONFIG_PER_256_Val);   // 256 clocks of 1024 Hz: 250 ms
    for (int i = 0; i < 10; i++) {
      delay(100);
      WDT->CLEAR.reg = WDT_CLEAR_CLEAR_KEY;
      while (WDT->STATUS.bit.SYNCBUSY) {}
    }
    Serial.println("HANG");
    Serial.flush();
    for (;;) {}
  case 'z':
    RTC->MODE0.COMP[0].reg = rtc() + 1024;
    while (RTC->MODE0.STATUS.bit.SYNCBUSY) {}
    standby(" after ");
    break;
  case 'p':
    clock(GCM_EIC, 4);                  // the edge is seen with a clock that runs in STANDBY
    EIC->WAKEUP.reg |= 1 << 14;
    standby(" after ");
    break;
  case 'b': detector(SYSCTRL_BOD33_ACTION_INTERRUPT); Serial.println("DETECTOR"); break;
  case 'B': detector(SYSCTRL_BOD33_ACTION_RESET); Serial.println("DETECTOR"); break;
  }
}
