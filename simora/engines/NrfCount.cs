// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: what counting and sampling without the CPU needs on the nRF52840 and Renode lacks (nRF52840 Product Specification,
// chapters PPI, TIMER and QDEC). renode.py loads this file with `include @NrfCount.cs` and puts into the platform
//   ppi: Miscellaneous.SimoraNrfPpi @ sysbus 0x4001F000      (in place of NRF52840_PPI)
//   timer0: Timers.SimoraNrfTimer @ sysbus 0x40008000        (in place of NRF52840_Timer, same properties)
//   rtc0: Timers.SimoraNrfRtc @ sysbus 0x4000B000            (in place of NRF52840_RTC, same properties)
//   qdec: Timers.SimoraNrfQdec @ sysbus 0x40012000  with port0, port1 and -> nvic@18
// PPI: Renode's holds a task back until the machine synchronises, so two samples of a fast stream arrived at one time. Here a
// task runs at the event's own time. Channels 0..19 with FORK and the groups; not the preprogrammed channels 20..31 (radio, RTC0).
// TIMER: Renode's, with SHORTS (COMPARE[n]_CLEAR, COMPARE[n]_STOP), which it leaves out.
// QDEC: A and B are sampled every SAMPLEPER while they move (an idle pair costs no simulation time, so the phase of the sampling
// starts at the first edge), ACC and ACCDBL with their limits, REPORTRDY, DBLRDY, ACCOF, all tasks, SHORTS.
// Strict: ENABLE and START first, PSEL.A and PSEL.B connected to pins that are inputs with their input buffer on.
// Not modelled in QDEC: the debounce filter (DBFEN), the LED output, SAMPLERDY while nothing moves.
using System;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.GPIOPort;
using Antmicro.Renode.Peripherals.Miscellaneous;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraNrfPpi : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNrfPpi(IMachine machine)
        {
            this.machine = machine;
            for(var n = 0; n < Channels; n++)
            {
                var channel = n;
                heard[n] = offset => Event(channel, offset);
            }
        }

        public long Size { get { return 0x1000; } }

        public void Reset()
        {
            for(var n = 0; n < Channels; n++) { Listen(n, 0); }
            Array.Clear(tep, 0, Channels);
            Array.Clear(fork, 0, Channels);
            Array.Clear(group, 0, group.Length);
            enabled = 0;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x500 && offset <= 0x508) { return enabled; }
            if(offset >= 0x510 && offset < 0x510 + 8 * Channels)
            {
                var n = (offset - 0x510) / 8;
                return offset % 8 == 0 ? eep[n] : tep[n];
            }
            if(offset >= 0x800 && offset < 0x818) { return group[(offset - 0x800) / 4]; }
            return offset >= 0x910 && offset < 0x910 + 4 * Channels ? fork[(offset - 0x910) / 4] : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 0x30)
            {
                if((value & 1) != 0) { enabled = offset % 8 == 0 ? enabled | group[offset / 8] : enabled & ~group[offset / 8]; }
            }
            else if(offset == 0x500) { enabled = value; }
            else if(offset == 0x504) { enabled |= value; }
            else if(offset == 0x508) { enabled &= ~value; }
            else if(offset >= 0x510 && offset < 0x510 + 8 * Channels)
            {
                var n = (int)((offset - 0x510) / 8);
                if(offset % 8 == 0) { Listen(n, value); } else { tep[n] = value; }
            }
            else if(offset >= 0x800 && offset < 0x818) { group[(offset - 0x800) / 4] = value; }
            else if(offset >= 0x910 && offset < 0x910 + 4 * Channels) { fork[(offset - 0x910) / 4] = value; }
        }

        private void Listen(int n, uint address)
        {
            if(source[n] != null) { source[n].EventTriggered -= heard[n]; }
            source[n] = null;
            eep[n] = address;
            if(address == 0) { return; }
            source[n] = machine.GetSystemBus(this).WhatPeripheralIsAt(address) as INRFEventProvider;
            if(source[n] == null)
            {
                this.Log(LogLevel.Error, "Simora: channel {0}: the events of the unit at 0x{1:X8} do not reach the PPI here", n, address);
                return;
            }
            source[n].EventTriggered += heard[n];
        }

        private void Event(int n, uint offset)
        {
            if((eep[n] & 0xFFF) != offset || (enabled >> n & 1) == 0) { return; }
            if(tep[n] != 0) { machine.GetSystemBus(this).WriteDoubleWord(tep[n], 1); }
            if(fork[n] != 0) { machine.GetSystemBus(this).WriteDoubleWord(fork[n], 1); }
        }

        private const int Channels = 20;
        private readonly IMachine machine;
        private readonly uint[] eep = new uint[Channels], tep = new uint[Channels], fork = new uint[Channels], group = new uint[6];
        private readonly INRFEventProvider[] source = new INRFEventProvider[Channels];
        private readonly Action<uint>[] heard = new Action<uint>[Channels];
        private uint enabled;
    }
}

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraNrfTimer : NRF52840_Timer, IDoubleWordPeripheral
    {
        public SimoraNrfTimer(IMachine machine, int numberOfEvents) : base(machine, numberOfEvents)
        {
            EventTriggered += offset =>
            {
                var n = (int)(offset - 0x140) / 4;
                if(n < 0 || n > 5) { return; }
                if((shorts >> n & 1) != 0) { base.WriteDoubleWord(0x00C, 1); }
                if((shorts >> (8 + n) & 1) != 0) { base.WriteDoubleWord(0x004, 1); }
            };
        }

        public new void Reset()
        {
            shorts = 0;
            base.Reset();
        }

        public new uint ReadDoubleWord(long offset) { return offset == 0x200 ? shorts : base.ReadDoubleWord(offset); }

        public new void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x200) { shorts = value & 0x3F3F; } else { base.WriteDoubleWord(offset, value); }
        }

        private uint shorts;
    }

    // The RTC. Bringing Renode's clock up to date at every read of COUNTER cost an Arduino delay(), which reads it in a loop, 15 s of real time for a second.
    // The value is kept for an eighth of a 32768 Hz tick's instructions, as long as no slice ended and nothing was written.
    public class SimoraNrfRtc : NRF52840_RTC, IDoubleWordPeripheral
    {
        public SimoraNrfRtc(IMachine machine, int numberOfEvents) : base(machine, numberOfEvents) { this.machine = machine; }

        public new void Reset()
        {
            fresh = false;
            base.Reset();
        }

        public new uint ReadDoubleWord(long offset)
        {
            if(offset != 0x504) { return base.ReadDoubleWord(offset); }
            cpu = cpu ?? machine.SystemBus.GetCPUs().OfType<TranslationCPU>().FirstOrDefault();
            if(cpu == null) { return base.ReadDoubleWord(offset); }
            var ins = cpu.ExecutedInstructions;
            if(!fresh || ins - ran >= keep || machine.ElapsedVirtualTime.TimeElapsed != at)     // ins below ran wraps to a large number
            {
                seen = base.ReadDoubleWord(offset);
                at = machine.ElapsedVirtualTime.TimeElapsed;
                ran = cpu.ExecutedInstructions;
                keep = cpu.PerformanceInMips * 1000000UL / 32768 / 8;
                fresh = true;
            }
            return seen;
        }

        public new void WriteDoubleWord(long offset, uint value)
        {
            fresh = false;
            base.WriteDoubleWord(offset, value);
        }

        private readonly IMachine machine;
        private TranslationCPU cpu;
        private TimeInterval at;
        private ulong ran, keep;
        private uint seen;
        private bool fresh;
    }

    public class SimoraNrfQdec : IDoubleWordPeripheral, IKnownSize, INRFEventProvider
    {
        public SimoraNrfQdec(IMachine machine, NRF52840_GPIO port0, NRF52840_GPIO port1)
        {
            ports = new[] { port0, port1 };
            IRQ = new GPIO();
            tick = new LimitTimer(machine.ClockSource, 1000000, this, "simora-nrf-qdec", 128, Direction.Descending, false,
                                  WorkMode.Periodic, true, true, 1);
            tick.LimitReached += Sample;
            foreach(var port in ports)
            {
                port.PinChanged += (pin, level) => { if(running && !tick.Enabled) { Wake(); } };
            }
            Reset();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public event Action<uint> EventTriggered;

        public void Reset()
        {
            Array.Clear(regs, 0, regs.Length);
            regs[Led / 4] = regs[PselA / 4] = regs[PselB / 4] = 0xFFFFFFFF;
            regs[0x540 / 4] = 0x10;
            events = inten = 0;
            acc = dbl = samples = 0;
            running = false;
            tick.Enabled = false;
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x100 && offset < 0x114) { return events >> (int)((offset - 0x100) / 4) & 1; }
            switch(offset)
            {
            case 0x304: case 0x308: return inten;
            case 0x514: return (uint)acc;
            case 0x544: return (uint)dbl;
            default: return offset >= 0x200 && offset < 0x550 ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x100 && offset < 0x114)
            {
                var bit = 1u << (int)((offset - 0x100) / 4);
                events = (value & 1) != 0 ? events | bit : events & ~bit;
                Update();
                return;
            }
            switch(offset)
            {
            case 0x000: if((value & 1) != 0) { Start(); } break;
            case 0x004: if((value & 1) != 0) { Stop(); } break;
            case 0x008: if((value & 1) != 0) { Take(true, true); } break;
            case 0x00C: if((value & 1) != 0) { Take(true, false); } break;
            case 0x010: if((value & 1) != 0) { Take(false, true); } break;
            case 0x304: inten |= value; Update(); break;
            case 0x308: inten &= ~value; Update(); break;
            case 0x500:
                regs[0x500 / 4] = value & 1;
                if((value & 1) == 0) { running = tick.Enabled = false; }
                break;
            case 0x50C: case 0x514: case 0x518: case 0x544: case 0x548: break;   // read only
            default:
                if(offset >= 0x200 && offset < 0x550) { regs[offset / 4] = value; }
                break;
            }
        }

        private void Start()
        {
            if(regs[0x500 / 4] == 0)
            {
                this.Log(LogLevel.Error, "Simora: START while the QDEC is off (ENABLE)");
                return;
            }
            foreach(var at in new[] { PselA, PselB })
            {
                var n = regs[at / 4];
                var why = (n >> 31) != 0 ? "is not connected (PSEL)" : Pin(n) == null ? "is no pin of this chip" :
                          Pin(n).Direction != NRF52840_GPIO.PinDirection.Input || !Pin(n).InputOverride ? "is not an input with its buffer on (PIN_CNF)" : null;
                if(why != null)
                {
                    this.Log(LogLevel.Error, "Simora: QDEC: {0} {1}", at == PselA ? "A" : "B", why);
                    return;
                }
            }
            if(regs[0x528 / 4] != 0) { this.Log(LogLevel.Warning, "Simora: QDEC: the debounce filter is not modelled"); }
            before = Levels();
            samples = 0;
            running = true;
        }

        private void Stop()
        {
            running = tick.Enabled = false;
            Raise(4);
        }

        private NRF52840_GPIO.Pin Pin(uint n) { return (n & 0x3F) < 48 ? ports[n >> 5 & 1].Pins[n & 31] : null; }

        private int Levels() { return (Pin(regs[PselA / 4]).InputValue ? 2 : 0) | (Pin(regs[PselB / 4]).InputValue ? 1 : 0); }

        private void Wake()
        {
            if(Levels() == before) { return; }
            tick.Limit = 128u << (int)Math.Min(regs[0x508 / 4], 10u);
            tick.ResetValue();
            tick.Enabled = true;
        }

        private void Sample()
        {
            var now = Levels();
            var moved = now != before;
            var step = Step[before * 4 + now];                 // the specification's table "Sampled value encoding"
            before = now;
            regs[0x50C / 4] = (uint)step;
            Raise(0);
            samples++;
            if(step == 2)
            {
                if(dbl < 15) { dbl++; } else { Raise(2); }
            }
            else if(step != 0)
            {
                if(acc + step > 1023 || acc + step < -1024) { Raise(2); } else { acc += step; }
            }
            if(samples >= Report[Math.Min(regs[0x510 / 4], 8u)])
            {
                samples = 0;
                if(acc != 0) { Raise(1); }
                if(dbl != 0) { Raise(3); }
            }
            if(!moved && acc == 0 && dbl == 0) { tick.Enabled = false; }
        }

        private void Take(bool a, bool d)
        {
            if(a) { regs[0x518 / 4] = (uint)acc; acc = 0; }
            if(d) { regs[0x548 / 4] = (uint)dbl; dbl = 0; }
        }

        private void Raise(int n)   // 0 SAMPLERDY, 1 REPORTRDY, 2 ACCOF, 3 DBLRDY, 4 STOPPED
        {
            events |= 1u << n;
            Update();
            var handler = EventTriggered;
            if(handler != null) { handler((uint)(0x100 + 4 * n)); }
            var shorts = regs[0x200 / 4];
            if(n == 1 && (shorts & 1) != 0 || n == 0 && (shorts & 0x40) != 0) { Take(true, true); }
            if(n == 1 && (shorts & 4) != 0) { Take(true, false); }
            if(n == 3 && (shorts & 0x10) != 0) { Take(false, true); }
            if(n == 0 && (shorts & 2) != 0 || n == 1 && (shorts & 8) != 0 || n == 3 && (shorts & 0x20) != 0) { Stop(); }
        }

        private void Update() { IRQ.Set((events & inten) != 0); }

        private static readonly int[] Step = { 0, 1, -1, 2, -1, 0, 2, 1, 1, 2, 0, -1, 2, -1, 1, 0 };   // before (A, B), now (A, B)
        private static readonly int[] Report = { 10, 40, 80, 120, 160, 200, 240, 280, 1 };
        private const int Led = 0x51C, PselA = 0x520, PselB = 0x524;
        private readonly NRF52840_GPIO[] ports;
        private readonly LimitTimer tick;
        private readonly uint[] regs = new uint[0x550 / 4];
        private uint events, inten;
        private int acc, dbl, samples, before;
        private bool running;
    }
}
