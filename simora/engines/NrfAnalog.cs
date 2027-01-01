// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the nRF52840's analog-to-digital converter (SAADC) and pulse width units (PWM0..3) for Renode, which has neither;
// from the nRF52840 Product Specification v1.1 (chapters 6.23 and 6.17). renode.py loads this file with
// `include @NrfAnalog.cs` and puts into the platform
//   adc1: Analog.SimoraNrfSaadc @ sysbus 0x40007000
//       -> nvic@7
//   pwm0: Timers.SimoraNrfPwm @ sysbus 0x4001C000
//       -> nvic@28
// SAADC: `SetChannelVoltage(ain, volts)` gives AIN0..7 a voltage. START takes PTR and MAXCNT, SAMPLE converts the enabled
// channels one after the other, each tACQ + 2 us (tCONV, the maximum); RESULT = V x GAIN / REFERENCE x 2^bits, no noise,
// no gain or offset error; limits, differential inputs, OVERSAMPLE with and without BURST, the internal sample timer,
// CALIBRATEOFFSET (done after 1 ms: the specification gives no time). VDD is a parameter (3.3 V assumed).
// Strict: ENABLE and START before SAMPLE, results go to RAM only, no SAMPLE while converting or into a full buffer.
// Not modelled: source resistance against tACQ, the resistor ladder, VDDH.
// PWM: 15-bit counter up or up-and-down at 16 MHz / 2^PRESCALER, both sequences with REFRESH, ENDDELAY, LOOP, NEXTSTEP,
// the four decoder modes, SHORTS. COUNTERTOP acts from the next loaded value or period on, a value at the start of a
// period. The output goes to the pin of PSEL.OUT through Renode's GPIO port, so everything wired to that pin sees it; when
// the unit stops, the pin gets back the level OUT had when the unit took it.
// Strict: ENABLE first, sequences in RAM, the pin must be an output (DIR).
using System;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.GPIOPort;
using Antmicro.Renode.Peripherals.Miscellaneous;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Analog
{
    public class SimoraNrfSaadc : IDoubleWordPeripheral, IKnownSize, INRFEventProvider
    {
        public SimoraNrfSaadc(IMachine machine, double vdd = 3.3)
        {
            this.machine = machine;
            input = new SimoraVolts(machine, 8);
            this.vdd = vdd;
            IRQ = new GPIO();
            convert = Clock("simora-nrf-saadc", Converted);
            sample = Clock("simora-nrf-saadc-rate", () => { Again(sample, regs[Rate / 4] & 0x7FF); Sample(); });
            calibrate = Clock("simora-nrf-saadc-cal", () => { calibrate.Enabled = false; Raise(0x110); });
            Reset();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public event Action<uint> EventTriggered;

        // A scenario's signal: the file simora/signals.py wrote (AnalogSignal.cs)
        public void SetChannelSignal(int ain, string path) => input.Follow(ain, path);

        public double Vdd { get { return vdd; } set { vdd = value; } }       // the step `supply`

        public void SetChannelVoltage(int ain, double volts)
        {
            if(ain < 0 || ain > 7) { throw new ArgumentException("AIN0..AIN7"); }
            if(volts > vdd + 0.05 || volts < -0.05)
            {
                this.Log(LogLevel.Warning, "Simora: {0} V on AIN{1} is outside 0..VDD ({2} V)", volts, ain, vdd);
            }
            input[ain] = volts;
        }

        public void Reset()                    // the voltages come from outside and stay
        {
            Array.Clear(regs, 0, regs.Length);
            for(var n = 0; n < 8; n++)
            {
                regs[Ch(n, 8)] = 0x00020000;
                regs[Ch(n, 12)] = 0x7FFF8000;
            }
            regs[Resolution / 4] = 1;
            events = inten = 0;
            started = false;
            channel = -1;
            convert.Reset();
            sample.Reset();
            calibrate.Reset();
            convert.EventEnabled = sample.EventEnabled = calibrate.EventEnabled = true;
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x100 && offset < 0x180) { return (events >> (int)((offset - 0x100) / 4)) & 1; }
            switch(offset)
            {
            case 0x300: case 0x304: case 0x308: return inten;
            case 0x400: return channel >= 0 ? 1u : 0;
            default: return offset >= 0x500 && offset < 0x640 ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x100 && offset < 0x180)
            {
                var bit = 1u << (int)((offset - 0x100) / 4);
                events = (value & 1) != 0 ? events | bit : events & ~bit;
                Update();
                return;
            }
            switch(offset)
            {
            case 0x000: if((value & 1) != 0) { Start(); } break;
            case 0x004: if((value & 1) != 0) { Sample(); } break;
            case 0x008: if((value & 1) != 0) { Stop(); } break;
            case 0x00C:
                if((value & 1) != 0 && Enabled("CALIBRATEOFFSET")) { Again(calibrate, 16000); }
                break;
            case 0x300: inten = value; Update(); break;
            case 0x304: inten |= value; Update(); break;
            case 0x308: inten &= ~value; Update(); break;
            case Amount: break;
            case 0x500:
                regs[0x500 / 4] = value & 1;
                if((value & 1) == 0) { Halt(); }
                break;
            default:
                if(offset >= 0x500 && offset < 0x640) { regs[offset / 4] = value; }
                break;
            }
        }

        private static int Ch(int n, int field) { return (0x510 + 0x10 * n + field) / 4; }

        private bool Enabled(string task)
        {
            if(regs[0x500 / 4] == 1) { return true; }
            this.Log(LogLevel.Error, "Simora: {0} while the SAADC is off (ENABLE)", task);
            return false;
        }

        private void Start()
        {
            if(!Enabled("START")) { return; }
            at = regs[Ptr / 4];
            left = regs[MaxCount / 4] & 0x7FFF;
            regs[Amount / 4] = 0;
            if(left != 0 && at >> 28 != 2)
            {
                this.Log(LogLevel.Error, "Simora: RESULT.PTR 0x{0:X8} is not in RAM: EasyDMA cannot reach it", at);
                return;
            }
            started = true;
            taken = 0;
            sum = 0;
            Raise(0x100);
            if((regs[Rate / 4] & 0x1000) != 0)
            {
                Again(sample, regs[Rate / 4] & 0x7FF);
            }
        }

        private void Halt()
        {
            started = false;
            channel = -1;
            convert.Enabled = sample.Enabled = false;
        }

        private void Stop()
        {
            if(!Enabled("STOP")) { return; }
            Halt();
            Raise(0x114);
        }

        private void Sample()
        {
            if(!Enabled("SAMPLE")) { return; }
            if(!started || left == 0 || channel >= 0)
            {
                this.Log(LogLevel.Error, "Simora: SAMPLE ignored: {0}", !started ? "START comes first" :
                         left == 0 ? "the result buffer is full" : "the last conversion still runs");
                return;
            }
            Next(0);
        }

        private void Next(int from)
        {
            for(channel = from; channel < 8 && regs[Ch(channel, 0)] == 0; channel++) { }
            if(channel == 8)
            {
                channel = -1;
                if(from == 0) { this.Log(LogLevel.Error, "Simora: SAMPLE without an input (CH[n].PSELP)"); }
                return;
            }
            var acquire = new[] { 3u, 5u, 10u, 15u, 20u, 40u, 40u, 40u }[regs[Ch(channel, 8)] >> 16 & 7];
            Again(convert, (acquire + 2) * 16 * (Burst ? 1u << Over : 1));
        }

        private bool Burst { get { return channel >= 0 && (regs[Ch(channel, 8)] >> 24 & 1) != 0; } }
        private int Over { get { return (int)Math.Min(8, regs[Oversample / 4] & 15); } }

        private void Converted()
        {
            convert.Enabled = false;
            if(channel < 0 || !started) { return; }
            var n = channel;
            var value = Convert(n);
            var all = 1 << Over;
            taken += Burst ? all : 1;
            sum += (long)value * (Burst ? all : 1);
            Raise(0x108);                                     // DONE
            if(taken >= all)
            {
                value = (int)(sum / taken);
                taken = 0;
                sum = 0;
                Raise(0x10C);                                 // RESULTDONE
                Limits(n, value);
                machine.GetSystemBus(this).WriteWord(at, (ushort)(short)value);
                at += 2;
                left--;
                regs[Amount / 4]++;
                if(left == 0)
                {
                    channel = -1;
                    sample.Enabled = false;
                    Raise(0x104);                             // END
                    return;
                }
            }
            Next(n + 1);
        }

        private int Convert(int n)
        {
            var config = regs[Ch(n, 8)];
            var gain = new[] { 1.0 / 6, 1.0 / 5, 1.0 / 4, 1.0 / 3, 1.0 / 2, 1, 2, 4 }[config >> 8 & 7];
            var reference = (config >> 12 & 1) != 0 ? vdd / 4 : 0.6;
            var differential = (config >> 20 & 1) != 0;
            var volts = Input(regs[Ch(n, 0)]) - (differential ? Input(regs[Ch(n, 4)]) : 0);
            var bits = 8 + 2 * (int)(regs[Resolution / 4] & 3) - (differential ? 1 : 0);
            var full = 1 << bits;
            return (int)Math.Max(differential ? -full : 0, Math.Min(full - 1, Math.Floor(volts * gain / reference * full + 1e-6)));
        }

        private double Input(uint select)
        {
            select &= 0x1F;
            return select >= 1 && select <= 8 ? input[(int)select - 1] : select == 9 ? vdd : 0;
        }

        private void Limits(int n, int value)
        {
            var limit = regs[Ch(n, 12)];
            if(value >= (short)(limit >> 16)) { Raise(0x118 + 8 * n); }
            if(value <= (short)limit) { Raise(0x11C + 8 * n); }
        }

        private void Raise(int offset)
        {
            events |= 1u << ((offset - 0x100) / 4);
            Update();
            var handler = EventTriggered;
            if(handler != null) { handler((uint)offset); }
        }

        private void Update() { IRQ.Set((events & inten) != 0); }

        private static void Again(LimitTimer timer, ulong ticks)
        {
            timer.Enabled = false;
            timer.Limit = Math.Max(1, ticks);
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 16000000, this, name, 1, Direction.Descending, false,
                                       WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private const int Resolution = 0x5F0, Oversample = 0x5F4, Rate = 0x5F8, Ptr = 0x62C, MaxCount = 0x630, Amount = 0x634;

        private readonly IMachine machine;
        private double vdd;
        private readonly LimitTimer convert, sample, calibrate;
        private readonly SimoraVolts input;
        private readonly uint[] regs = new uint[0x640 / 4];
        private uint events, inten, at, left;
        private int channel, taken;
        private long sum;
        private bool started;
    }
}

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraNrfPwm : IDoubleWordPeripheral, IKnownSize, INRFEventProvider
    {
        public SimoraNrfPwm(IMachine machine)
        {
            this.machine = machine;
            IRQ = new GPIO();
            period = Clock("simora-nrf-pwm", PeriodEnd);
            for(var c = 0; c < 4; c++)
            {
                var ch = c;
                edge[c] = Clock("simora-nrf-pwm-edge" + c, () => Edge(ch));
            }
            Reset();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public event Action<uint> EventTriggered;

        public void Reset()                       // the GPIO ports reset their pins themselves
        {
            Array.Clear(regs, 0, regs.Length);
            regs[0x508 / 4] = 0x3FF;
            regs[0x528 / 4] = regs[0x548 / 4] = 1;
            for(var c = 0; c < 4; c++) { regs[0x560 / 4 + c] = 0xFFFFFFFF; pin[c] = null; }
            events = inten = 0;
            running = stopping = false;
            pending = -1;
            foreach(var t in edge.Concat(new[] { period })) { t.Reset(); t.EventEnabled = true; }
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x100 && offset < 0x180) { return (events >> (int)((offset - 0x100) / 4)) & 1; }
            switch(offset)
            {
            case 0x300: case 0x304: case 0x308: return inten;
            default: return offset == 0x200 || offset >= 0x500 && offset < 0x570 ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x100 && offset < 0x180)
            {
                var bit = 1u << (int)((offset - 0x100) / 4);
                events = (value & 1) != 0 ? events | bit : events & ~bit;
                Update();
                return;
            }
            switch(offset)
            {
            case 0x004: if((value & 1) != 0) { Stop(); } break;
            case 0x008: case 0x00C: if((value & 1) != 0) { Start((int)(offset - 8) / 4); } break;
            case 0x010: if((value & 1) != 0 && running && NextStep) { step = true; } break;
            case 0x300: inten = value; Update(); break;
            case 0x304: inten |= value; Update(); break;
            case 0x308: inten &= ~value; Update(); break;
            case 0x500:
                regs[0x500 / 4] = value & 1;
                if((value & 1) == 0) { running = false; Release(); }
                break;
            default:
                if(offset == 0x200 || offset >= 0x500 && offset < 0x570) { regs[offset / 4] = value; }
                break;
            }
        }

        private uint Seq(int n, int field) { return regs[(0x520 + 0x20 * n + field) / 4]; }
        private int Load { get { return (int)(regs[0x510 / 4] & 3); } }
        private bool NextStep { get { return (regs[0x510 / 4] & 0x100) != 0; } }
        private int Words { get { return new[] { 1, 2, 4, 4 }[Load]; } }

        private void Start(int n)
        {
            if(regs[0x500 / 4] != 1) { this.Log(LogLevel.Error, "Simora: SEQSTART while the PWM is off (ENABLE)"); return; }
            if(Seq(n, 0) >> 28 != 2 || (Seq(n, 4) & 0x7FFF) == 0)
            {
                this.Log(LogLevel.Error, "Simora: SEQSTART[{0}] without a sequence in RAM (PTR 0x{1:X8}, CNT {2})", n, Seq(n, 0), Seq(n, 4));
                return;
            }
            pending = n;
            loops = (int)(regs[0x514 / 4] & 0xFFFF);
            stopping = false;
            if(running) { return; }               // from the next period on
            running = true;
            for(var c = 0; c < 4; c++) { Take(c); }
            Period();
        }

        private void Stop()
        {
            if(running) { stopping = true; }      // at the end of the period
            else { Raise(0x104); }
        }

        private void Period()                     // the start of one
        {
            if(pending >= 0)
            {
                seq = pending;
                pending = -1;
                next = Seq(seq, 0);
                count = Seq(seq, 4) & 0x7FFF;
                Value();
                Raise(0x108 + 4 * seq);
                Ending();
            }
            else if(count > 0 && (NextStep ? step : hold == 0))
            {
                Value();
                Ending();
            }
            else if(count == 0 && loops > 0 && hold == 0)
            {
                if(seq == 1 && --loops == 0)
                {
                    Raise(0x11C);                 // LOOPSDONE
                    if((regs[0x200 / 4] & 4) != 0) { Start(0); }
                    if((regs[0x200 / 4] & 8) != 0) { Start(1); }
                    if((regs[0x200 / 4] & 16) != 0) { stopping = true; }
                }
                else
                {
                    pending = 1 - seq;
                }
                if(pending >= 0) { Period(); return; }
            }
            else if(hold > 0)
            {
                hold--;
            }
            if(Load != 3) { top = regs[0x508 / 4] & 0x7FFF; }
            if(top < 3) { this.Log(LogLevel.Error, "Simora: COUNTERTOP {0} is below 3", top); top = 3; }
            var clock = 16000000UL >> (int)(regs[0x50C / 4] & 7);
            var down = (regs[0x504 / 4] & 1) != 0;
            Again(period, clock, down ? 2 * top : top);
            for(var c = 0; c < 4; c++)
            {
                if(pin[c] == null) { continue; }
                edge[c].Enabled = false;
                var compare = Math.Min(value[c] & 0x7FFF, top);
                var first = (value[c] & 0x8000) != 0;                      // falling edge first: starts high
                back[c] = 0;
                if(compare == 0 || compare == top) { pin[c].Set(first == (compare != 0)); continue; }
                pin[c].Set(first);
                back[c] = down ? 2 * (top - compare) : 0;
                Again(edge[c], clock, compare);
            }
        }

        private void Value()                      // the next word or words from RAM
        {
            var words = new uint[4];
            for(var i = 0; i < Words && count > 0; i++, next += 2, count--)
            {
                words[i] = machine.GetSystemBus(this).ReadWord(next);
            }
            for(var c = 0; c < 4; c++)
            {
                value[c] = words[Load == 0 ? 0 : Load == 1 ? c / 2 : c];
            }
            if(Load == 3) { top = value[3] & 0x7FFF; value[3] = 0; }
            hold = Seq(seq, 8) & 0xFFFFFF;
            step = false;
        }

        private void Ending()
        {
            if(count > 0) { return; }
            hold += Seq(seq, 12) & 0xFFFFFF;
            Raise(0x110 + 4 * seq);               // SEQEND: the last value has started
            if((regs[0x200 / 4] & (1u << seq)) != 0) { stopping = true; }
        }

        private void PeriodEnd()
        {
            period.Enabled = false;
            if(!running) { return; }
            Raise(0x118);
            if(!running) { return; }
            if(stopping)
            {
                running = stopping = false;
                Release();
                Raise(0x104);
                return;
            }
            Period();
        }

        private void Edge(int c)
        {
            edge[c].Enabled = false;
            if(!running || pin[c] == null) { return; }
            pin[c].Set(!pin[c].IsSet);
            if(back[c] != 0)
            {
                Again(edge[c], edge[c].Frequency, back[c]);
                back[c] = 0;
            }
        }

        private void Take(int c)
        {
            var select = regs[0x560 / 4 + c];
            if(select >> 31 != 0 || Load == 3 && c == 3) { return; }
            BaseGPIOPort port;
            if(!machine.TryGetByName("sysbus.gpio" + (select >> 5 & 1), out port)) { return; }
            var number = (int)(select & 31);
            if((machine.GetSystemBus(this).ReadDoubleWord(0x50000514UL + 0x300 * (select >> 5 & 1)) >> number & 1) == 0)
            {
                this.Log(LogLevel.Error, "Simora: PWM on P{0}.{1:00}, which is not an output (DIR)", select >> 5 & 1, number);
                return;
            }
            for(var other = 0; other < c; other++)
            {
                if(pin[other] == port.Connections[number]) { return; }     // Arduino's core gives all four channels one pin: the first drives it
            }
            pin[c] = port.Connections[number];
            idle[c] = pin[c].IsSet;
        }

        private void Release()
        {
            period.Enabled = false;
            for(var c = 0; c < 4; c++)
            {
                edge[c].Enabled = false;
                if(pin[c] != null) { pin[c].Set(idle[c]); }
                pin[c] = null;
            }
        }

        private void Raise(int offset)
        {
            events |= 1u << ((offset - 0x100) / 4);
            Update();
            var handler = EventTriggered;
            if(handler != null) { handler((uint)offset); }
        }

        private void Update() { IRQ.Set((events & inten) != 0); }

        private static void Again(LimitTimer timer, ulong clock, ulong ticks)
        {
            timer.Enabled = false;
            timer.Frequency = clock;
            timer.Limit = Math.Max(1, ticks);
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 16000000, this, name, 1, Direction.Descending, false,
                                       WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private readonly IMachine machine;
        private readonly LimitTimer period;
        private readonly LimitTimer[] edge = new LimitTimer[4];
        private readonly IGPIO[] pin = new IGPIO[4];
        private readonly bool[] idle = new bool[4];
        private readonly uint[] back = new uint[4], value = new uint[4];
        private readonly uint[] regs = new uint[0x570 / 4];
        private uint events, inten, next, count, hold, top;
        private int seq, pending, loops;
        private bool running, stopping, step;
    }
}
