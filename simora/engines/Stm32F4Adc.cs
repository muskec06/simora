// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32F4 ADC1 (RM0383 chapter 11) for Renode, which has no F4 ADC. Loaded with
// `include @Stm32F4Adc.cs` and placed over ADC1 and its common registers:
//   adc1: Analog.SimoraStm32F4Adc @ sysbus 0x40012000
//       IRQ -> nvic@18
// Single, software-started regular conversions as STM32Cube's HAL does them: CR2.SWSTART converts the
// first channel of SQR3 at once (12, 10, 8 or 6 bit, right or left aligned), sets SR.EOC (and STRT), raises
// IRQ when CR1.EOCIE is set; reading DR clears EOC. Channel voltages come from the scenario
// (SetChannelVoltage); channel 17 is VREFINT (1.21 V), channel 16 the temperature sensor (25 C).
// External trigger (CR2.EXTEN != 0): the TRGO of TIM2 (EXTSEL 6) or TIM3 (EXTSEL 8) starts a conversion each
// update event; the timer's own registers (CEN, PSC, ARR; Renode keeps no CR2.MMS, so any master mode counts) give the rate, looked at every 1 ms
// while a trigger is armed, then one conversion per period, with the timer clock set by TimerHz. DMA reads DR through the
// system bus (Stm32F4Dma.cs) and so clears EOC.
// Not modelled: scan and continuous sequences, injected channels, other trigger sources, watchdog.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Analog
{
    public class SimoraStm32F4Adc : IDoubleWordPeripheral, IWordPeripheral, IKnownSize
    {
        public SimoraStm32F4Adc(IMachine machine)
        {
            this.machine = machine;
            volts_ = new SimoraVolts(machine, 19);
            IRQ = new GPIO();
            DmaRequest = new GPIO();
            poll = new LimitTimer(machine.ClockSource, 1000000, this, "simora-adc-trigger", 1000, Direction.Descending, false,
                                  WorkMode.Periodic, true, true);
            poll.LimitReached += Trigger;
            Reset();
        }

        public GPIO IRQ { get; }
        public GPIO DmaRequest { get; }   // to the DMAs of Simora: a triggered conversion is ready
        public long Size => 0x400;
        public double Vdda { get; set; } = 3.3;
        public long TimerHz { get; set; } = 10000000;

        public void SetChannelVoltage(int channel, double volts)
        {
            if(channel < 0 || channel >= volts_.Length)
            {
                this.Log(LogLevel.Warning, "no ADC channel {0}", channel);
                return;
            }
            volts_[channel] = volts;
        }

        // A scenario's signal: the file simora/signals.py wrote (AnalogSignal.cs)
        public void SetChannelSignal(int channel, string path) => volts_.Follow(channel, path);

        public double GetChannelVoltage(int channel) => volts_[channel];

        public void Reset()
        {
            sr = cr1 = cr2 = smpr1 = smpr2 = sqr1 = sqr2 = sqr3 = dr = ccr = 0;
            volts_.Clear();
            volts_[16] = 0.76;   // temperature sensor at 25 C (V25, datasheet typical)
            volts_[17] = 1.21;   // VREFINT typical
            IRQ.Unset();
            poll.Enabled = false;
            running = false;
            poll.Limit = 1000;
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0x00: return sr;
                case 0x04: return cr1;
                case 0x08: return cr2;
                case 0x0C: return smpr1;
                case 0x10: return smpr2;
                case 0x2C: return sqr1;
                case 0x30: return sqr2;
                case 0x34: return sqr3;
                case 0x4C:
                    sr &= ~EOC;
                    UpdateIrq();
                    return dr;
                case 0x300: return (sr & 0x3F);   // CSR: ADC1 flags
                case 0x304: return ccr;
                default: return 0;
            }
        }

        // 16-bit access (the DMA reads DR with PSIZE = 16 bit)
        public ushort ReadWord(long offset) => (ushort)(ReadDoubleWord(offset & ~3L) >> (int)(8 * (offset & 2)));

        public void WriteWord(long offset, ushort value) => WriteDoubleWord(offset & ~3L, value);

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0x00: sr &= value & 0x3F; UpdateIrq(); break;   // rc_w0
                case 0x04: cr1 = value; UpdateIrq(); break;
                case 0x08:
                    cr2 = value & ~SWSTART;
                    poll.Enabled = (cr2 & EXTEN) != 0 && (cr2 & ADON) != 0;
                    running = false;
            poll.Limit = 1000;
                    if((value & SWSTART) != 0 && (cr2 & ADON) != 0)
                    {
                        Convert();
                    }
                    break;
                case 0x0C: smpr1 = value; break;
                case 0x10: smpr2 = value; break;
                case 0x2C: sqr1 = value; break;
                case 0x30: sqr2 = value; break;
                case 0x34: sqr3 = value; break;
                case 0x304: ccr = value; break;
                default: break;
            }
        }

        // From the monitor (strict boards): "channel,pin,register,mask,value ...", the pin is in analog mode when register & mask
        // is the value (simora/stm32gen.py, analog_pins). A channel whose pin is not reads 0, as the reference manuals demand it.
        public void AnalogPins(string text)
        {
            pins = text;
        }

        private bool Analog(int channel)
        {
            foreach(var pin in pins.Split(' '))
            {
                var t = pin.Split(',');
                if(pin == "" || t[0] != channel.ToString())
                {
                    continue;
                }
                var value = machine.SystemBus.ReadDoubleWord(System.Convert.ToUInt64(t[2], 16)) & System.Convert.ToUInt32(t[3], 16);
                if(value == System.Convert.ToUInt32(t[4], 16))
                {
                    return true;
                }
                this.Log(LogLevel.Warning, "chip setup: adc1 lacks analog {0}", t[1]);
                return false;
            }
            return true;
        }

        private void Convert(double when = -1)
        {
            volts_.When = when;
            var channel = (int)(sqr3 & 0x1F);
            var bits = 12 - 2 * (int)((cr1 >> 24) & 3);   // RES: 12, 10, 8, 6 bit
            var max = (1u << bits) - 1;
            var v = (channel == 16 || channel == 17) && (ccr & (1u << 23)) == 0 || !Analog(channel) ? 0.0 : volts_[channel];   // TSVREFE
            var raw = (uint)Math.Round(Math.Max(0.0, Math.Min(1.0, v / Vdda)) * max);
            dr = (cr2 & ALIGN) != 0 ? raw << (16 - bits) : raw;
            sr |= EOC | STRT;
            UpdateIrq();
        }

        // One conversion further: its time, and whole microseconds to the next one that keep the timer's rate on average
        private void Pace()
        {
            next += period;
            var limit = (ulong)(Math.Round((next + period) / 1000) - Math.Round(next / 1000));
            if(limit != poll.Limit)
            {
                poll.Limit = limit;
            }
        }

        // Idle: look at the timer every 1 ms. Once it runs, one conversion per update event (the period read from
        // PSC and ARR, on average exactly), the timer looked at again every 256 conversions.
        private void Trigger()
        {
            ulong timer = ((cr2 >> 24) & 0xF) == 6 ? 0x40000000UL : ((cr2 >> 24) & 0xF) == 8 ? 0x40000400UL : 0UL;
            if(timer == 0)
            {
                return;
            }
            if(running && (++count & 0xFF) != 0)
            {
                Pace();
                Convert(next);
                DmaRequest.Blink();
                return;
            }
            var bus = machine.SystemBus;
            var on = (bus.ReadDoubleWord(timer) & 1) != 0;
            if(!on)
            {
                running = false;
                poll.Limit = 1000;
                return;
            }
            var psc = bus.ReadDoubleWord(timer + 0x28);
            var arr = bus.ReadDoubleWord(timer + 0x2C);
            next = running ? next + period : volts_.Now;   // the clock moves in steps, the conversions come one period after the other
            period = Math.Max(5000.0, (psc + 1.0) * (arr + 1.0) * 1e9 / TimerHz);
            next -= period;
            Pace();
            running = true;
            Convert(next);
            DmaRequest.Blink();
        }

        private void UpdateIrq() => IRQ.Set((sr & EOC) != 0 && (cr1 & EOCIE) != 0);

        private const uint ADON = 1, ALIGN = 1u << 11, EXTEN = 3u << 28, SWSTART = 1u << 30, EOC = 1u << 1, STRT = 1u << 4, EOCIE = 1u << 5;
        private readonly IMachine machine;
        private readonly LimitTimer poll;
        private bool running;
        private double next, period;   // when the running stream converts and how often, ns
        private uint count;
        private uint sr, cr1, cr2, smpr1, smpr2, sqr1, sqr2, sqr3, dr, ccr;
        private string pins = "";
        private readonly SimoraVolts volts_;
    }
}
