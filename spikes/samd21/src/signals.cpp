// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// The SAM D21's ADC, DAC, TC, TCC and event system by their registers. What is right follows from the data sheet's formulas (Atmel-42181G: ADC 32.6, TC 29.6.2, TCC 30.6.2,
// DAC 34.6.3, temperature 36.9.8) and the voltages and the wave that the scenario puts on the pins: A3 (PA4) 50 mV, A4 (PA5) 500 mV, D5 (PA15) 2 kHz with 25 %.
#include <Arduino.h>

static const double VDD = 3.3, LOW_V = 0.05, HIGH_V = 0.5, WAVE_HZ = 2000, WAVE_DUTY = 0.25;
static const uint32_t CLOCK = 48000000;

static void check(const char *name, double got, double want, double slack) {
  Serial.print(name);
  const bool ok = got >= want - slack && got <= want + slack;
  if (ok) {
    Serial.println(" ok");
    return;
  }
  Serial.print(" is ");
  Serial.print(got);
  Serial.print(", not ");
  Serial.println(want);
}

static void clock(uint32_t id) {
  GCLK->CLKCTRL.reg = GCLK_CLKCTRL_CLKEN | GCLK_CLKCTRL_GEN_GCLK0 | GCLK_CLKCTRL_ID(id);
  while (GCLK->STATUS.bit.SYNCBUSY) {}
}

// --- ADC ---

static void adc_ready() {
  while (ADC->STATUS.bit.SYNCBUSY) {}
}

static int adc(uint32_t ref, uint32_t gain, uint32_t pos, uint32_t neg, uint32_t ctrlb, uint32_t avg = 0) {
  ADC->CTRLA.reg = 0;
  adc_ready();
  ADC->REFCTRL.reg = ref;
  ADC->AVGCTRL.reg = avg;
  ADC->SAMPCTRL.reg = 0;
  ADC->CTRLB.reg = ctrlb | ADC_CTRLB_PRESCALER_DIV32;
  adc_ready();
  ADC->INPUTCTRL.reg = gain | ADC_INPUTCTRL_MUXPOS(pos) | ADC_INPUTCTRL_MUXNEG(neg);
  adc_ready();
  ADC->CTRLA.reg = ADC_CTRLA_ENABLE;
  adc_ready();
  ADC->INTFLAG.reg = 0xF;
  ADC->SWTRIG.reg = ADC_SWTRIG_START;
  while (!ADC->INTFLAG.bit.RESRDY) {}
  return ctrlb & ADC_CTRLB_DIFFMODE ? (int16_t)ADC->RESULT.reg : ADC->RESULT.reg;
}

static const uint32_t GND_ = 0x18, LO = 4, HI = 5;

static void adc_rows() {
  check("ADC gain 1", adc(ADC_REFCTRL_REFSEL_INT1V, ADC_INPUTCTRL_GAIN_1X, HI, GND_, 0), HIGH_V * 4096, 1);
  check("ADC gain 16", adc(ADC_REFCTRL_REFSEL_INT1V, ADC_INPUTCTRL_GAIN_16X, LO, GND_, 0), LOW_V * 16 * 4096, 1);
  check("ADC 1/1.48", adc(ADC_REFCTRL_REFSEL_INTVCC0, ADC_INPUTCTRL_GAIN_1X, HI, GND_, ADC_CTRLB_RESSEL_10BIT), HIGH_V / (VDD / 1.48) * 1024, 1);
  check("ADC difference", adc(ADC_REFCTRL_REFSEL_INTVCC1, ADC_INPUTCTRL_GAIN_1X, LO, HI, ADC_CTRLB_DIFFMODE), (LOW_V - HIGH_V) / (VDD / 2) * 2048, 1);
  check("ADC mean of 64", adc(ADC_REFCTRL_REFSEL_INT1V, ADC_INPUTCTRL_GAIN_1X, HI, GND_, ADC_CTRLB_RESSEL_16BIT, ADC_AVGCTRL_SAMPLENUM_64 | ADC_AVGCTRL_ADJRES(4)), HIGH_V * 4096, 1);
  check("ADC 16 bits", adc(ADC_REFCTRL_REFSEL_INT1V, ADC_INPUTCTRL_GAIN_1X, HI, GND_, ADC_CTRLB_RESSEL_16BIT, ADC_AVGCTRL_SAMPLENUM_256), HIGH_V * 65536, 16);
  ADC->OFFSETCORR.reg = 100;
  ADC->GAINCORR.reg = 1024;
  check("ADC corrected", adc(ADC_REFCTRL_REFSEL_INT1V, ADC_INPUTCTRL_GAIN_1X, HI, GND_, ADC_CTRLB_CORREN), (HIGH_V * 4096 - 100) * 0.5, 1);
  SYSCTRL->VREF.reg |= SYSCTRL_VREF_TSEN;
  check("ADC temperature", adc(ADC_REFCTRL_REFSEL_INT1V, ADC_INPUTCTRL_GAIN_1X, ADC_INPUTCTRL_MUXPOS_TEMP_Val, GND_, 0), 0.667 * 4096, 1);
  check("ADC supply", adc(ADC_REFCTRL_REFSEL_INT1V, ADC_INPUTCTRL_GAIN_1X, ADC_INPUTCTRL_MUXPOS_SCALEDIOVCC_Val, GND_, 0), VDD / 4 * 4096, 1);
}

static volatile uint32_t inside, conversions;
void ADC_Handler() {
  if (ADC->INTFLAG.bit.WINMON) inside++;
  conversions++;
  ADC->INTFLAG.reg = 0xF;
  (void)ADC->RESULT.reg;
}

static void adc_time() {   // free running: resolution / 2 periods of CLK_ADC, here 48 MHz / 512; the window is open for the value
  ADC->CTRLA.reg = 0;
  adc_ready();
  ADC->CTRLB.reg = ADC_CTRLB_PRESCALER_DIV512 | ADC_CTRLB_FREERUN;
  ADC->WINCTRL.reg = ADC_WINCTRL_WINMODE_MODE3;
  ADC->WINLT.reg = (uint16_t)(HIGH_V * 4096 - 20);
  ADC->WINUT.reg = (uint16_t)(HIGH_V * 4096 + 20);
  ADC->INPUTCTRL.reg = ADC_INPUTCTRL_GAIN_1X | ADC_INPUTCTRL_MUXPOS(HI) | ADC_INPUTCTRL_MUXNEG(GND_);
  ADC->INTENSET.reg = ADC_INTENSET_RESRDY;
  NVIC_EnableIRQ(ADC_IRQn);
  ADC->CTRLA.reg = ADC_CTRLA_ENABLE;
  ADC->SWTRIG.reg = ADC_SWTRIG_START;
  delay(20);
  ADC->CTRLA.reg = 0;
  const uint32_t n = conversions;
  check("ADC rate", n, 0.02 * CLOCK / 512 / 6, 3);
  check("ADC window", inside, n, 1);
  ADC->CTRLB.reg = ADC_CTRLB_PRESCALER_DIV32;
  ADC->WINCTRL.reg = 0;
}

// --- DAC ---

static void dac_row() {
  clock(GCM_DAC);
  DAC->CTRLB.reg = DAC_CTRLB_REFSEL_AVCC | DAC_CTRLB_EOEN;
  DAC->DATA.reg = 300;
  DAC->CTRLA.reg = DAC_CTRLA_ENABLE;
  while (DAC->STATUS.bit.SYNCBUSY) {}
  ADC->INTENCLR.reg = 0xF;
  check("DAC", adc(ADC_REFCTRL_REFSEL_INTVCC1, ADC_INPUTCTRL_GAIN_DIV2, ADC_INPUTCTRL_MUXPOS_DAC_Val, GND_, 0), 300 / 1023.0 * 4096, 1);
}

// --- TC ---

static volatile uint32_t ticks;
void TC3_Handler() {
  TC3->COUNT16.INTFLAG.reg = TC_INTFLAG_OVF;
  ticks++;
}

static void tc_rows() {
  clock(GCM_TCC2_TC3);
  clock(GCM_TC4_TC5);
  TC3->COUNT16.CTRLA.reg = TC_CTRLA_MODE_COUNT16 | TC_CTRLA_WAVEGEN_MFRQ | TC_CTRLA_PRESCALER_DIV16;
  TC3->COUNT16.CC[0].reg = CLOCK / 16 / 1000 - 1;   // f = clock / (N (TOP + 1)): 1 kHz
  TC3->COUNT16.INTENSET.reg = TC_INTENSET_OVF;
  NVIC_EnableIRQ(TC3_IRQn);
  TC3->COUNT16.CTRLA.reg |= TC_CTRLA_ENABLE;
  delay(50);
  TC3->COUNT16.CTRLA.reg &= ~TC_CTRLA_ENABLE;
  check("TC3 1 kHz", ticks, 50, 1);

  TC4->COUNT32.CTRLA.reg = TC_CTRLA_MODE_COUNT32;
  TC4->COUNT32.CTRLA.reg |= TC_CTRLA_ENABLE;
  const uint32_t from = micros();
  TC4->COUNT32.COUNT.reg = 0;
  delay(20);
  const uint32_t count = TC4->COUNT32.COUNT.reg, us = micros() - from;
  check("TC4 32 bits", count, us * 48.0, 48 * 30);
  TC4->COUNT32.CTRLA.reg = TC_CTRLA_SWRST;

  TC5->COUNT8.CTRLA.reg = TC_CTRLA_MODE_COUNT8 | TC_CTRLA_PRESCALER_DIV1024;
  TC5->COUNT8.PER.reg = 199;
  TC5->COUNT8.CTRLBSET.reg = TC_CTRLBSET_ONESHOT;
  const uint32_t start = micros();
  TC5->COUNT8.CTRLA.reg |= TC_CTRLA_ENABLE;
  while (!TC5->COUNT8.STATUS.bit.STOP) {}
  check("TC5 one shot", micros() - start, 200 * 1024 / 48.0, 30);
  TC5->COUNT8.CTRLA.reg = TC_CTRLA_SWRST;
}

// D5 (PA15, EXTINT15) is an event as long as it is high; TC4 takes its period and its pulse (PPW)
static void capture_rows() {
  PM->APBCMASK.reg |= PM_APBCMASK_EVSYS;
  PORT->Group[0].PINCFG[15].reg = PORT_PINCFG_PMUXEN | PORT_PINCFG_INEN;
  PORT->Group[0].PMUX[7].bit.PMUXO = 0;
  EIC->CTRL.reg = 0;
  clock(GCM_EIC);
  EIC->CONFIG[1].bit.SENSE7 = EIC_CONFIG_SENSE7_HIGH_Val;
  EIC->EVCTRL.reg |= EIC_EVCTRL_EXTINTEO15;
  EIC->CTRL.reg = EIC_CTRL_ENABLE;
  EVSYS->USER.reg = EVSYS_USER_CHANNEL(1) | EVSYS_USER_USER(EVSYS_ID_USER_TC4_EVU);
  EVSYS->CHANNEL.reg = EVSYS_CHANNEL_CHANNEL(0) | EVSYS_CHANNEL_PATH_ASYNCHRONOUS | EVSYS_CHANNEL_EVGEN(EVSYS_ID_GEN_EIC_EXTINT_15);
  TC4->COUNT16.CTRLA.reg = TC_CTRLA_MODE_COUNT16 | TC_CTRLA_PRESCALER_DIV4;
  TC4->COUNT16.EVCTRL.reg = TC_EVCTRL_TCEI | TC_EVCTRL_EVACT_PPW;
  TC4->COUNT16.CTRLC.reg = TC_CTRLC_CPTEN(3);
  TC4->COUNT16.CTRLA.reg |= TC_CTRLA_ENABLE;
  delay(5);
  const double unit = CLOCK / 4.0;
  check("TC4 period", unit / TC4->COUNT16.CC[0].reg, WAVE_HZ, WAVE_HZ * 0.01);
  check("TC4 pulse", TC4->COUNT16.CC[1].reg / unit, WAVE_DUTY / WAVE_HZ, 3e-6);
  TC4->COUNT16.CTRLA.reg = TC_CTRLA_SWRST;
}

// The overflow of TC5 starts the ADC (synchronous path), 1000 times a second; nobody else does
static void event_rows() {
  clock(GCM_EVSYS_CHANNEL_1);
  EVSYS->USER.reg = EVSYS_USER_CHANNEL(2) | EVSYS_USER_USER(EVSYS_ID_USER_ADC_START);
  EVSYS->CHANNEL.reg = EVSYS_CHANNEL_CHANNEL(1) | EVSYS_CHANNEL_PATH_RESYNCHRONIZED | EVSYS_CHANNEL_EDGSEL_RISING_EDGE | EVSYS_CHANNEL_EVGEN(EVSYS_ID_GEN_TC5_OVF);
  TC5->COUNT16.CTRLA.reg = TC_CTRLA_MODE_COUNT16 | TC_CTRLA_WAVEGEN_MFRQ;
  TC5->COUNT16.CC[0].reg = CLOCK / 1000 - 1;
  TC5->COUNT16.EVCTRL.reg = TC_EVCTRL_OVFEO;
  conversions = 0;
  ADC->EVCTRL.reg = ADC_EVCTRL_STARTEI;
  ADC->INTFLAG.reg = 0xF;
  ADC->INTENSET.reg = ADC_INTENSET_RESRDY;
  TC5->COUNT16.CTRLA.reg |= TC_CTRLA_ENABLE;
  delay(20);
  ADC->INTENCLR.reg = 0xF;
  check("TC5 starts the ADC", conversions, 20, 1);
}

// --- TCC ---

static void mux(int pin, uint32_t function) {
  if (pin & 1) PORT->Group[0].PMUX[pin / 2].bit.PMUXO = function; else PORT->Group[0].PMUX[pin / 2].bit.PMUXE = function;
  PORT->Group[0].PINCFG[pin].reg = PORT_PINCFG_PMUXEN;
}

static void tcc_rows() {
  clock(GCM_TCC0_TCC1);
  mux(8, 4);    // D4: TCC0/WO0
  mux(9, 4);    // D3: TCC0/WO1, inverted
  mux(6, 4);    // D8: TCC1/WO0, two slopes
  TCC0->WAVE.reg = TCC_WAVE_WAVEGEN_NPWM;
  TCC0->DRVCTRL.reg = TCC_DRVCTRL_INVEN1;
  TCC0->PER.reg = CLOCK / 5000 - 1;           // f = clock / (N (PER + 1)): 5 kHz
  TCC0->CC[0].reg = CLOCK / 5000 * 3 / 10;    // 30 %
  TCC0->CC[1].reg = CLOCK / 5000 * 3 / 10;    // inverted: 70 %
  TCC0->CTRLA.reg = TCC_CTRLA_ENABLE;
  TCC1->WAVE.reg = TCC_WAVE_WAVEGEN_DSBOTTOM;
  TCC1->PER.reg = CLOCK / 2 / 8 / 2000;       // f = clock / (2 N PER): 2 kHz
  TCC1->CC[0].reg = CLOCK / 2 / 8 / 2000 / 5; // the pulse is 2 N (PER - CC): 80 %
  TCC1->CTRLA.reg = TCC_CTRLA_PRESCALER_DIV8;
  TCC1->CTRLA.reg |= TCC_CTRLA_ENABLE;
  delay(10);
  TCC0->CTRLBSET.reg = TCC_CTRLBSET_CMD_READSYNC;
  while (TCC0->SYNCBUSY.bit.COUNT) {}
  check("TCC0 count", TCC0->COUNT.reg < CLOCK / 5000, 1, 0);
}

void setup() {
  Serial.begin(115200);
  Serial.println("START signals");
  PORT->Group[0].PINCFG[4].reg = PORT->Group[0].PINCFG[5].reg = PORT_PINCFG_PMUXEN;
  PORT->Group[0].PMUX[2].reg = 0x11;
  PORT->Group[0].PINCFG[2].reg = PORT_PINCFG_PMUXEN;
  PORT->Group[0].PMUX[1].reg = 0x01;
  adc_rows();
  adc_time();
  dac_row();
  tc_rows();
  capture_rows();
  event_rows();
  tcc_rows();
  Serial.println("WAVES");
  delay(300);
  TCC0->CCB[0].reg = CLOCK / 5000 / 2;        // taken at the cycle's end
  Serial.println("WAVES 2");
}

void loop() {}
