// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32F1, STM32L4 and STM32G0 ADC1 for Renode (it has no F1 or L4 ADC, and its G0 model does not keep the
// sampling-time bits the HAL reads back). Loaded with `include @Stm32Adc.cs`:
//   adc1: Analog.SimoraStm32Adc @ sysbus 0x40012400       layout: "f1"   (RM0008 chapter 11)
//   adc1: Analog.SimoraStm32Adc @ sysbus 0x50040000       layout: "l4"   (RM0351 chapter 18, ADC1 + common registers)
//   adc1: Analog.SimoraStm32Adc @ sysbus 0x40012400       layout: "g0"   (RM0444 chapter 15)
//   adc1: Analog.SimoraStm32Adc @ sysbus 0x50000000       layout: "g4"   (RM0440 chapter 21: as L4 but for the internal channels, CFGR.EXTSEL at bit 5 and CFGR.ALIGN at bit 15)
//   adc1: Analog.SimoraStm32Adc @ sysbus 0x40022000       layout: "h7"   (RM0433 chapter 25: as G4 but for 8 to 16 bits in CFGR.RES, the channel
//       preselection PCSEL, no channel without it, DMNGT in place of DMAEN; layout "h7-3" is ADC3, the one with the internal channels)
// Regular conversions as STM32Cube's HAL does them, single, in sequences and continuous (one conversion each 10 us there, not the time that the
// sampling time and the clock give; a sequence that the CPU reads waits for each read instead of an overrun),
// 12, 10, 8 or 6 bit (L4), right or left aligned. Channel voltages come from the scenario (SetChannelVoltage), the
// internal channels are VREFINT (1.21 V) and the temperature sensor (25 C), each only while its enable bit is set.
//   f1: CR2.ADON enables; SWSTART converts at once (SQR3 SQ1), sets SR.EOC; CAL and RSTCAL finish at once; DR read clears EOC.
//       Channels: 16 temperature, 17 VREFINT (CR2.TSVREFE).
//   l4: CR.ADCAL finishes at once, ADEN sets ISR.ADRDY, ADDIS clears both, ADSTART converts (SQR1 SQ1) and sets ISR.EOC and
//       EOS; DEEPPWD and ADVREGEN are kept as written. Channels: 0 VREFINT (CCR.VREFEN), 17 temperature (CCR.TSEN); G4: 18 and 16.
//   g0: as l4 (no DEEPPWD), the channel is SQ1 (the low nibble of CHSELR) when CFGR1.CHSELRMOD is set, else the lowest set bit of CHSELR, ISR.CCRDY is set after every
//       configuration write, ADCAL also sets ISR.EOCAL. Channels: 12 temperature (CCR.TSEN), 13 VREFINT (CCR.VREFEN); C0 (`c0`): 9 and 10, inputs up to 22.
// F1 only: with CR2.EXTTRIG and EXTSEL = 100 (TIM3_TRGO) one conversion per update event of TIM3 (the period from its PSC and
// ARR, the clock from TimerHz); the channel DMA reads DR as 16 bit (Stm32ChannelDma.cs asks when CR2.DMA and SR.EOC).
// L4 and G0: with CFGR.EXTEN != 0 ADSTART arms the ADC instead of converting; EXTSEL = TIM3_TRGO (L4 and G4 0100, G0 011) or TIM2_TRGO
// (L4 and G4 1011, G0 010) then gives one conversion per update event of that timer, as on F1; ADSTP, ADDIS and a new ADSTART disarm or
// re-arm. The channel DMA reads DR when CFGR.DMAEN and ISR.EOC.
// Not modelled: injected channels, other triggers, watchdogs, oversampling.
using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Analog
{
    public class SimoraStm32Adc : IDoubleWordPeripheral, IWordPeripheral, IKnownSize
    {
        public SimoraStm32Adc(IMachine machine, string layout = "f1")
        {
            c0 = layout == "c0";
            g0 = layout == "g0" || c0;
            g4 = layout == "g4";
            h7 = layout.StartsWith("h7");
            adc3 = layout == "h7-3";
            l4 = layout == "l4" || g0 || g4 || h7;
            this.machine = machine;
            volts_ = new SimoraVolts(machine, 23);
            IRQ = new GPIO();
            DmaRequest = new GPIO();
            poll = new LimitTimer(machine.ClockSource, 1000000, this, "simora-adc-trigger", 1000, Direction.Descending, false,
                                  WorkMode.Periodic, true, true);
            poll.LimitReached += Trigger;
            go = new LimitTimer(machine.ClockSource, 1000000, this, "simora-adc-next", StepUs, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            go.LimitReached += Continue;
            Reset();
        }

        public GPIO DmaRequest { get; }   // to the DMAs of Simora: a triggered conversion is ready
        public long TimerHz { get; set; } = 10000000;

        // 16-bit access (the DMA reads DR with PSIZE = 16 bit)
        public ushort ReadWord(long offset) => (ushort)(ReadDoubleWord(offset & ~3L) >> (int)(8 * (offset & 2)));

        public void WriteWord(long offset, ushort value) => WriteDoubleWord(offset & ~3L, value);

        public GPIO IRQ { get; }
        public long Size => 0x400;
        public double Vdda { get; set; } = 3.3;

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
            isr = ier = cr = cfgr = sr1 = cr1 = cr2 = sqr1 = sqr2 = sqr3 = sqr4 = dr = ccr = 0;
            smpr = chselr = cfgr2 = pcsel = 0;
            if(l4 && !g0) { cr = DeepPwd; }
            volts_.Clear();
            int ts = c0 ? 9 : g0 ? 12 : l4 && !g4 ? 17 : 16, vref = c0 ? 10 : g0 ? 13 : g4 ? 18 : l4 ? 0 : 17;
            if(h7)
            {
                if(adc3) { volts_[18] = 0.62; volts_[19] = 1.21; }   // STM32H743 datasheet: V30; VREFINT 1.216 V typical, the 1.21 V of the others here
                isr = LdoRdy;
            }
            else
            {
            volts_[ts] = 0.76;     // temperature sensor at 25 C (V25, datasheet typical)
            volts_[vref] = l4 ? 1.21 : 1.20;   // VREFINT typical (F1 datasheet 1.20 V, which Verino assumes: no factory reading)
            }
            IRQ.Unset();
            poll.Enabled = false;
            poll.Limit = 1000;
            running = false;
            armed = false;
            go.Enabled = false;
            rank = 0;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(l4)
            {
                switch(offset)
                {
                    case 0x00: return isr;
                    case 0x04: return ier;
                    case 0x08: return cr;
                    case 0x0C: return cfgr;
                    case 0x10: return cfgr2;
                    case 0x14: return smpr;
                    case 0x1C: return pcsel;
                    case 0x28: return chselr;
                    case 0x30: return sqr1;
                    case 0x34: return sqr2;
                    case 0x38: return sqr3;
                    case 0x3C: return sqr4;
                    case 0x40:
                        isr &= rank > 0 ? ~Eoc : ~(Eoc | Eos);
                        UpdateIrq();
                        AfterRead();
                        return dr;
                    case 0x308: return ccr;
                    default: return 0;
                }
            }
            switch(offset)
            {
                case 0x00: return sr1;
                case 0x04: return cr1;
                case 0x08: return cr2;
                case 0x2C: return sqr1;
                case 0x30: return sqr2;
                case 0x34: return sqr3;
                case 0x4C: sr1 &= ~F1Eoc; UpdateIrq(); return dr;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(l4)
            {
                switch(offset)
                {
                    case 0x00: isr &= ~(value & ~LdoRdy); UpdateIrq(); break;   // write 1 to clear
                    case 0x04: ier = value; UpdateIrq(); break;
                    case 0x08: WriteCrL4(value); break;
                    case 0x0C: cfgr = value; CfgDone(); break;
                    case 0x10: cfgr2 = value; CfgDone(); break;
                    case 0x14: smpr = value; CfgDone(); break;
                    case 0x1C: pcsel = value; break;
                    case 0x28: chselr = value; CfgDone(); break;
                    case 0x30: sqr1 = value; break;
                    case 0x34: sqr2 = value; break;
                    case 0x38: sqr3 = value; break;
                    case 0x3C: sqr4 = value; break;
                    case 0x308: ccr = value; break;
                }
                return;
            }
            switch(offset)
            {
                case 0x00: sr1 &= value & 0x1F; UpdateIrq(); break;   // rc_w0
                case 0x04: cr1 = value; UpdateIrq(); break;
                case 0x08:
                    // CAL and RSTCAL finish at once; SWSTART is an action, not a state
                    cr2 = value & ~(F1Cal | F1RstCal | F1SwStart);
                    poll.Enabled = !l4 && (cr2 & F1ExtTrig) != 0 && (cr2 & F1Adon) != 0 && ((cr2 >> 17) & 7) == 4;   // TIM3_TRGO
                    running = false;
                    poll.Limit = 1000;
                    if((cr2 & F1Adon) == 0)
                    {
                        go.Enabled = false;
                    }
                    if((value & F1SwStart) != 0 && (cr2 & F1Adon) != 0)
                    {
                        rank = 0;
                        Sequence();
                    }
                    break;
                case 0x2C: sqr1 = value; break;
                case 0x30: sqr2 = value; break;
                case 0x34: sqr3 = value; break;
            }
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

        // F1 external trigger: TIM3's TRGO (EXTSEL = 100). Idle: look at the timer every 1 ms. Once it runs, one
        // conversion per update event (the period read from PSC and ARR, on average exactly), the timer looked at again
        // every 256 conversions. Renode's timer keeps no CR2.MMS, so any master mode counts.
        private void Trigger()
        {
            if(running && (++count & 0xFF) != 0)
            {
                Pace();
                ConvertTriggered();
                return;
            }
            var bus = machine.SystemBus;
            var timer = TriggerTimer();
            if(timer == 0 || (bus.ReadDoubleWord(timer) & 1) == 0)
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
            ConvertTriggered();
        }

        // The timer that drives the armed ADC: F1 always TIM3; L4 and G0 by EXTSEL (TIM3 0x40000400, TIM2 0x40000000), 0 for others.
        private ulong TriggerTimer()
        {
            if(!l4)
            {
                return 0x40000400UL;
            }
            var sel = g0 ? (cfgr >> 6) & 7 : g4 || h7 ? (cfgr >> 5) & 31 : (cfgr >> 6) & 15;
            if(sel == (g0 ? 3u : 4u)) { return 0x40000400UL; }
            if(sel == (g0 ? 2u : 11u)) { return 0x40000000UL; }
            return 0;
        }

        private void ConvertTriggered()
        {
            volts_.When = next;
            rank = 0;
            Sequence();
            volts_.When = -1;
        }

        // The channels of a regular sequence, in order (RM0008 11.12.9 to 11, RM0351 18.6.11 to 14, RM0444 15.12.9).
        private int[] Channels()
        {
            var list = new List<int>();
            if(!l4)
            {
                var length = (cr1 & F1Scan) != 0 ? (int)(sqr1 >> 20 & 0xF) + 1 : 1;
                for(var n = 0; n < length; n++)
                {
                    list.Add((int)((n < 6 ? sqr3 >> (5 * n) : n < 12 ? sqr2 >> (5 * (n - 6)) : sqr1 >> (5 * (n - 12))) & 0x1F));
                }
            }
            else if(!g0)
            {
                for(var n = 1; n <= (int)(sqr1 & 0xF) + 1; n++)
                {
                    var word = n < 5 ? sqr1 : n < 10 ? sqr2 : n < 15 ? sqr3 : sqr4;
                    list.Add((int)(word >> (6 * (n % 5)) & 0x1F));
                }
            }
            else if((cfgr & (1u << 21)) != 0)   // CHSELRMOD = 1: SQ1 to SQ8 are the nibbles of CHSELR, 15 ends the sequence
            {
                for(var n = 0; n < 8 && (chselr >> (4 * n) & 0xF) != 15; n++)
                {
                    list.Add((int)(chselr >> (4 * n) & 0xF));
                }
            }
            else
            {
                for(var channel = 0; channel < volts_.Length; channel++)
                {
                    if((chselr & (1u << channel)) != 0) { list.Add(channel); }
                }
                if((cfgr & (1u << 2)) != 0) { list.Reverse(); }   // SCANDIR
            }
            if(list.Count == 0) { list.Add(-1); }
            return list.ToArray();
        }

        private bool Dma => l4 ? (cfgr & 1) != 0 : (cr2 & F1Dma) != 0;

        private bool Continuous => l4 ? (cfgr & 1u << 13) != 0 : (cr2 & F1Cont) != 0;

        // From the rank that is due: all of them at once when the DMA takes them (and on the F1, which tells the end of the sequence only), else one,
        // and the next when the CPU has read it. Continuous mode starts over StepUs after the last one for each rank.
        private void Sequence()
        {
            var channels = Channels();
            rank %= channels.Length;
            do
            {
                var channel = channels[rank];
                rank = (rank + 1) % channels.Length;
                if(l4)
                {
                    ConvertL4(channel, rank == 0);
                }
                else
                {
                    ConvertF1(channel);
                }
                if(Dma)
                {
                    DmaRequest.Blink();
                }
            }
            while(rank != 0 && (Dma || !l4));
            if(rank == 0 && Continuous)
            {
                Later((uint)channels.Length);
            }
            else if(rank == 0 && !armed)
            {
                cr &= ~AdStart;
            }
        }

        private void AfterRead()
        {
            if(rank > 0 && !Dma)
            {
                Later(1);
            }
        }

        private void Later(uint conversions)
        {
            go.Limit = StepUs * conversions;
            go.ResetValue();
            go.Enabled = true;
        }

        private void Continue()
        {
            go.Enabled = false;
            if(l4 ? (cr & AdEn) != 0 : (cr2 & F1Adon) != 0)
            {
                Sequence();
            }
        }

        private void Rearm()
        {
            // L4 and G0: armed = ADSTART given while EXTEN != 0 and the ADC enabled; started again at the next look at the timer
            poll.Enabled = l4 && armed && (cr & AdEn) != 0 && TriggerTimer() != 0;
            running = false;
            poll.Limit = 1000;
        }

        private void CfgDone()
        {
            if(g0)
            {
                isr |= CcRdy;
            }
        }

        private void WriteCrL4(uint value)
        {
            var old = cr;
            if((value & AdCal) != 0 && g0)
            {
                isr |= EoCal;
            }
            cr = (value & ~(AdCal | AdStart | AdStop | AdDis)) | (old & (AdEn | AdStart));
            if((value & AdEn) != 0 && (old & AdEn) == 0)
            {
                cr |= AdEn;
                isr |= AdRdy;
            }
            if((value & AdDis) != 0 && (cr & AdEn) != 0)
            {
                cr &= ~(AdEn | AdStart);
                isr &= ~AdRdy;
                armed = false;
                go.Enabled = false;
            }
            if((value & AdStop) != 0)
            {
                armed = false;
                go.Enabled = false;
                cr &= ~AdStart;
            }
            if((value & AdStart) != 0 && (old & AdStart) == 0 && (cr & AdEn) != 0)
            {
                if((cfgr & (3u << 10)) != 0)   // EXTEN: hardware trigger
                {
                    armed = true;
                }
                else
                {
                    cr |= AdStart;   // reads 1 as long as the sequence or continuous mode goes on
                    rank = 0;
                    Sequence();
                }
            }
            Rearm();
            UpdateIrq();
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
                var value = machine.SystemBus.ReadDoubleWord(Convert.ToUInt64(t[2], 16)) & Convert.ToUInt32(t[3], 16);
                if(value == Convert.ToUInt32(t[4], 16))
                {
                    return true;
                }
                this.Log(LogLevel.Warning, "chip setup: adc1 lacks analog {0}", t[1]);
                return false;
            }
            return true;
        }

        private uint Sample(int channel, int bits, bool left, bool internalOn)
        {
            var max = (1u << bits) - 1;
            var v = 0.0;
            if(channel >= 0 && channel < volts_.Length && internalOn && Analog(channel))
            {
                v = volts_[channel];
            }
            var raw = (uint)Math.Round(Math.Max(0.0, Math.Min(1.0, v / Vdda)) * max);
            return left ? raw << (16 - bits) : raw;
        }

        private void ConvertF1(int channel)
        {
            var internalOn = (channel != 16 && channel != 17) || (cr2 & F1TsVrefe) != 0;
            dr = Sample(channel, 12, (cr2 & F1Align) != 0, internalOn);
            sr1 |= F1Eoc | F1Strt;
            UpdateIrq();
        }

        private void ConvertL4(int channel, bool last)
        {
            var done = Eoc | EoSmp | (last ? Eos : 0);
            var vref = c0 ? 10 : g0 ? 13 : g4 ? 18 : 0;
            var ts = c0 ? 9 : g0 ? 12 : g4 ? 16 : 17;
            if(h7)
            {
                var res = (cfgr >> 2) & 7;   // 16, 14, 12, 10, -, 14, 12 (low power), 8 bits; revision Y had 8 bits at 100
                var on = !adc3 || (channel != 18 || (ccr & TsEn) != 0) && (channel != 19 || (ccr & VrefEn) != 0);
                if((pcsel & (1u << channel)) == 0 && !(adc3 && channel >= 17))   // the internal channels have no switch there (ST's HAL sets none)
                {
                    this.Log(LogLevel.Warning, "channel {0} is not in PCSEL: its switch is open, the reading is 0", channel);
                    on = false;
                }
                dr = Sample(channel, res < 4 ? 16 - 2 * (int)res : res == 5 ? 14 : res == 6 ? 12 : 8, false, on) << (int)(cfgr2 >> 28);
                isr |= done;
                UpdateIrq();
                return;
            }
            var internalOn = !(channel == vref && (ccr & VrefEn) == 0) && !(channel == ts && (ccr & TsEn) == 0);
            var bits = 12 - 2 * (int)((cfgr >> 3) & 3);   // RES: 12, 10, 8, 6 bit
            dr = Sample(channel, bits, (cfgr & (1u << (g4 ? 15 : 5))) != 0, internalOn);
            isr |= done;
            UpdateIrq();
        }

        private void UpdateIrq()
        {
            if(l4)
            {
                IRQ.Set(((isr & Eoc) != 0 && (ier & Eoc) != 0) || ((isr & Eos) != 0 && (ier & Eos) != 0));
            }
            else
            {
                IRQ.Set((sr1 & F1Eoc) != 0 && (cr1 & F1EocIe) != 0);
            }
        }

        private const uint F1Adon = 1, F1Cal = 1u << 2, F1RstCal = 1u << 3, F1Align = 1u << 11, F1ExtTrig = 1u << 20, F1SwStart = 1u << 22, F1TsVrefe = 1u << 23;
        private const uint F1Eoc = 1u << 1, F1Strt = 1u << 4, F1EocIe = 1u << 5;
        private const uint LdoRdy = 1u << 12, CcRdy = 1u << 13, EoCal = 1u << 11;
        private const uint AdRdy = 1, EoSmp = 1u << 1, Eoc = 1u << 2, Eos = 1u << 3;
        private const uint AdEn = 1, AdDis = 1u << 1, AdStart = 1u << 2, AdStop = 1u << 4, AdCal = 1u << 31, DeepPwd = 1u << 29;
        private const uint VrefEn = 1u << 22, TsEn = 1u << 23;
        private readonly IMachine machine;
        private readonly LimitTimer poll;
        private bool running, armed;
        private double next, period;   // when the running stream converts and how often, ns
        private uint count;
        private readonly bool l4, g0, g4, c0, h7, adc3;
        private uint smpr, chselr, cfgr2, pcsel;
        private uint isr, ier, cr, cfgr, sr1, cr1, cr2, sqr1, sqr2, sqr3, sqr4, dr, ccr;
        private int rank;
        private readonly LimitTimer go;
        private const ulong StepUs = 10;   // a conversion of a sequence or of continuous mode, whatever clock and sampling time are set
        private const uint F1Scan = 1u << 8, F1Dma = 1u << 8, F1Cont = 1u << 1;
        private string pins = "";
        private readonly SimoraVolts volts_;
    }
}
