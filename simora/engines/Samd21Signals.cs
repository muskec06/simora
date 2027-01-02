// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the SAM D21's event system (EVSYS), DMA controller (DMAC), ADC and DAC. Part of Samd21.cs: see there.
namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    using System;
    using System.Collections.Generic;
    using System.Linq;
    using Antmicro.Renode.Core;
    using Antmicro.Renode.Logging;
    using Antmicro.Renode.Peripherals.Bus;
    using Antmicro.Renode.Peripherals.Timers;
    using Antmicro.Renode.Time;

    // 12 channels: a generator to any number of users. The asynchronous path hands on the line's level, the two others one event for each edge that EDGSEL names and
    // need the channel's generic clock. Delays of the paths and overruns (OVR) are left out.
    public class SimoraSamEvsys : SimoraSamUnit
    {
        public SimoraSamEvsys(SimoraSamSys sys)
        {
            this.sys = sys;
            IRQ = new GPIO();
            Registers = new SimoraSamRegs(Read, Write, 0, 1, 4, 4, 8, 2, 0xC, 4, 0x10, 4, 0x14, 4, 0x18, 4);
            sys.Route = Route;
        }

        public GPIO IRQ { get; private set; }

        public override void Reset()
        {
            Array.Clear(channels, 0, Channels);
            Array.Clear(users, 0, users.Length);
            channel = user = inten = flags = 0;
            IRQ.Set(false);
        }

        // line: a generator whose line stays up or down (EIC on a level); otherwise a pulse
        private void Route(int generator, bool rises, bool line)
        {
            for(var n = 0; n < Channels; n++) { if((channels[n] >> 16 & 0x7F) == generator) { Pass(n, rises, line); } }
        }

        private void Pass(int n, bool rises, bool line)
        {
            if((channels[n] >> 24 & 3) != 2)
            {
                var edge = channels[n] >> 26 & 3;
                if(edge == 0) { sys.Lacks(this, "text channel " + n + " passes no event on: EDGSEL is 0 on a path that is not asynchronous"); return; }
                if(line && (edge & (rises ? 1 : 2)) == 0) { return; }
                if(sys.Gclk(7 + n, this) == 0) { return; }
                Flag(n);
                rises = true;
            }
            for(var u = 0; u < users.Length; u++)
            {
                Action<bool> act;
                if(users[u] != n + 1 || !sys.Users.TryGetValue(u, out act)) { continue; }
                var path = channels[n] >> 24 & 3;                             // table 23-6: ADC, AC, DAC and PTC take the asynchronous path only, the DMAC the resynchronized one
                if(u >= 0x17 ? path != 2 : u < 4 && path != 1)
                {
                    sys.Lacks(this, "text event user " + u + " (" + (u < 4 ? "DMAC" : "ADC, AC or DAC") + ") takes only the " + (u < 4 ? "resynchronized" : "asynchronous") + " path, and channel " + n + " has another");
                    continue;
                }
                act(rises);
            }
        }

        private void Flag(int n)
        {
            flags |= n < 8 ? 1u << 8 + n : 1u << 16 + n;
            IRQ.Set((flags & inten) != 0);
        }

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'C', 1)) { return 0; }
            switch(at)
            {
            case 4: return channels[channel] | channel;
            case 8: return user | (uint)users[user] << 8;
            case 0xC: return 0x000F00FF;                                      // all users ready, no channel busy
            case 0x10: case 0x14: return inten;
            case 0x18: return flags;
            default: return 0;
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'C', 1)) { return; }
            switch(at)
            {
            case 0: if((value & 1) != 0) { Reset(); } break;
            case 4:
                if((mask & 0xFF) != 0) { channel = Math.Min(value & 0xF, Channels - 1); }
                if((mask & ~0xFFu) == 0) { break; }                           // one byte: which channel is read
                channels[channel] = value & 0x0F7F0000;
                if((value & 0x100) != 0) { Pass((int)channel, true, false); }
                break;
            case 8:
                user = Math.Min(value & 0x1F, (uint)users.Length - 1);
                if((mask & 0xFF00) != 0) { users[user] = (int)(value >> 8 & 0x1F); }
                break;
            case 0x10: inten &= ~value; break;
            case 0x14: inten |= value; break;
            case 0x18: flags &= ~value; break;
            }
            IRQ.Set((flags & inten) != 0);
        }

        private const int Channels = 12;
        private readonly SimoraSamSys sys;
        private readonly uint[] channels = new uint[Channels];
        private readonly int[] users = new int[28];
        private uint channel, user, inten, flags;
    }

    // 12 channels with descriptors in the SRAM: beats, blocks and transactions, linked and suspended ones, event input and output, CRC-16 and CRC-32. The units ask
    // through sys.Requests (a line) and sys.Struck (a pulse). Beats are done at once; a block that a trigger starts as a whole ends after Cycles of CLK_AHB for
    // each beat, which the data sheet does not give (this model's assumption). The lowest channel of the lowest level number goes first; round robin is left out.
    public class SimoraSamDmac : SimoraSamUnit
    {
        public SimoraSamDmac(IMachine machine, SimoraSamSys sys)
        {
            this.machine = machine;
            this.sys = sys;
            IRQ = new GPIO();
            for(var n = 0; n < Count; n++) { channels[n] = new Channel(); }
            Registers = new SimoraSamRegs(Read, Write, 0, 2, 2, 2, 4, 4, 8, 4, 0xC, 1, 0xD, 1, 0xE, 1, 0x10, 4, 0x14, 4, 0x20, 2, 0x24, 4, 0x28, 4, 0x2C, 4, 0x30, 4, 0x34, 4, 0x38, 4,
                0x3F, 1, 0x40, 1, 0x44, 4, 0x4C, 1, 0x4D, 1, 0x4E, 1, 0x4F, 1);
            sys.Asked += Serve;
            sys.Struck += trigger => { foreach(var c in channels) { if(c.On && c.Trigger == trigger && c.Trigger != 0 && !c.ByEvent) { c.Pend = true; } } Serve(); };
            sys.DmaWants = (first, more) => (ctrl & 2) != 0 && channels.Any(c => c.On && c.Trigger >= first && c.Trigger <= first + more && c.Trigger != 0);
            for(var n = 0; n < 4; n++) { var c = channels[n]; sys.Users[n] = up => { if(up) { Event(c); } }; }
        }

        public GPIO IRQ { get; private set; }

        public override void Reset()
        {
            foreach(var c in channels) { Clear(c); }
            active = null;
            ctrl = crcctrl = baseAt = backAt = crc = crcIn = priority = 0;
            id = 0;
            Update();
        }

        private class Channel
        {
            public bool On, Pend, Busy, Suspended, Skip, Error, Loaded, Waits;
            public uint B, Inten, Flags, Left, Events;
            public ushort Control, Beats;
            public uint Source, Target, Next;
            public int Turn;
            public int Trigger { get { return (int)(B >> 8 & 0x3F); } }
            public int Act { get { return (int)(B >> 22 & 3); } }             // 0 block, 2 beat, 3 transaction
            public int EventAct { get { return (B & 8) != 0 ? (int)(B & 7) : 0; } }
            public bool ByEvent { get { return EventAct == 2 || EventAct == 3 || EventAct == 1; } }
        }

        private static void Clear(Channel c)
        {
            c.On = c.Pend = c.Busy = c.Suspended = c.Skip = c.Error = c.Loaded = c.Waits = false;
            c.B = c.Inten = c.Flags = c.Left = c.Events = 0;
            c.Turn++;
        }

        private void Event(Channel c)
        {
            if(!c.On) { return; }
            switch(c.EventAct)
            {
            case 1: if(c.Trigger == 0) { c.Pend = true; } break;
            case 2: case 3: c.Events = 1; break;
            case 4: Suspend(c); break;
            case 5: Resume(c); break;
            case 6: if(c.Suspended) { Resume(c); } else { c.Skip = true; } break;
            }
            Serve();
        }

        private bool Wanted(Channel c)                       // a transfer may begin: the pending flag, or the line of the unit
        {
            if(c.Pend) { return true; }
            if(c.Trigger == 0) { return false; }
            Func<bool> line;
            if(!sys.Requests.TryGetValue(c.Trigger, out line) || !line()) { return false; }
            if(c.EventAct == 2 || c.EventAct == 3 && c.Left == 0 || c.EventAct == 1)
            {
                if(c.Events == 0) { return false; }
                c.Events = 0;
            }
            return true;
        }

        private void Serve()
        {
            if(working || (ctrl & 2) == 0) { return; }
            working = true;
            try
            {
                for(var turns = 0; turns < 100000; turns++)
                {
                    Channel next = null;
                    foreach(var c in channels.OrderBy(c => c.B >> 5 & 3))
                    {
                        if(!c.On || c.Suspended || c.Waits || (ctrl >> 8 + (int)(c.B >> 5 & 3) & 1) == 0 || !Wanted(c)) { continue; }
                        next = c;
                        break;
                    }
                    if(next == null) { break; }
                    if(active != null && active != next && active.Loaded) { Back(active); }     // it loses the unit: only now its count is in the SRAM
                    active = next;
                    next.Pend = false;
                    Go(next);
                }
            }
            finally { working = false; }
            Update();
        }

        private void Go(Channel c)                           // one trigger's worth
        {
            c.Busy = true;
            if(c.Act == 2) { if(Beat(c) && c.Left == 0) { Ended(c); } c.Busy = c.Left > 0 && c.On; return; }
            uint beats = 0;
            if(!Load(c)) { c.Busy = false; return; }
            while(c.On && c.Left > 0) { if(!Beat(c)) { c.Busy = false; return; } beats++; }
            var hz = sys.Hclk;
            var turn = c.Turn;
            c.Waits = true;
            machine.ScheduleAction(TimeInterval.FromMicroseconds((ulong)Math.Max(1, Math.Round(hz > 0 ? beats * Cycles * 1e6 / hz : 1))), _ =>
            {
                if(turn != c.Turn) { return; }
                c.Waits = c.Busy = false;
                Ended(c);
                if(c.Act == 3 && c.On && !c.Suspended) { c.Pend = true; }     // a transaction goes on by itself
                Serve();
                Update();
            });
        }

        private bool Load(Channel c)
        {
            if(c.Loaded) { return true; }
            var at = c.Next;
            var bus = machine.SystemBus;
            c.Control = at == 0 ? (ushort)0 : bus.ReadWord(at);
            if((c.Control & 1) == 0)
            {
                c.Error = true;
                sys.Once("DMAC channel " + Array.IndexOf(channels, c) + ": the descriptor " + (at == 0 ? "is at address 0" : string.Format("at 0x{0:X8} is not valid", at)));
                Suspend(c);
                return false;
            }
            c.Beats = bus.ReadWord(at + 2);
            c.Left = c.Beats;
            c.Source = bus.ReadDoubleWord(at + 4);
            c.Target = bus.ReadDoubleWord(at + 8);
            c.Next = bus.ReadDoubleWord(at + 12);
            c.Loaded = true;
            Back(c);
            return true;
        }

        private void Back(Channel c)                         // the write-back section
        {
            if(backAt == 0) { return; }
            var bus = machine.SystemBus;
            var at = backAt + 16u * (uint)Array.IndexOf(channels, c);
            bus.WriteWord(at, (ushort)(c.Left == 0 ? c.Control & ~1 : c.Control));
            bus.WriteWord(at + 2, (ushort)c.Left);
            bus.WriteDoubleWord(at + 4, c.Source);
            bus.WriteDoubleWord(at + 8, c.Target);
            bus.WriteDoubleWord(at + 12, c.Next);
        }

        private bool Beat(Channel c)
        {
            if(!Load(c)) { return false; }
            int size = 1 << Math.Min(2, c.Control >> 8 & 3);
            var step = (uint)(size << (c.Control >> 13 & 7));
            var far = (c.Control >> 12 & 1) != 0;            // STEPSEL: the step is the source's
            uint from = c.Source, to = c.Target;             // the addresses are those after the last beat
            if((c.Control & 0x400) != 0) { from -= c.Left * (far ? step : (uint)size); }
            if((c.Control & 0x800) != 0) { to -= c.Left * (far ? (uint)size : step); }
            var bus = machine.SystemBus;
            if(!Mapped(from) || !Mapped(to) || from % size != 0 || to % size != 0)
            {
                sys.Once(string.Format("DMAC channel {0}: a bus error from 0x{1:X8} to 0x{2:X8}", Array.IndexOf(channels, c), from, to));
                c.Flags |= 1;
                Off(c);
                Update();
                return false;
            }
            var value = size == 1 ? bus.ReadByte(from) : size == 2 ? bus.ReadWord(from) : bus.ReadDoubleWord(from);
            c.Left--;
            if((crcctrl >> 8 & 0x3F) == 0x20 + Array.IndexOf(channels, c)) { Sum(value, size); }
            if(size == 1) { bus.WriteByte(to, (byte)value); } else if(size == 2) { bus.WriteWord(to, (ushort)value); } else { bus.WriteDoubleWord(to, value); }
            if((c.Control >> 1 & 3) == 3) { Tell(c); }
            return true;
        }

        private bool Mapped(uint at) { return machine.SystemBus.WhatIsAt(at) != null; }
        private void Tell(Channel c) { var n = Array.IndexOf(channels, c); if(n < 4 && (c.B & 0x10) != 0) { sys.Happens(30 + n); } }

        private void Ended(Channel c)                        // of a block
        {
            c.Loaded = false;
            Back(c);
            var act = c.Control >> 3 & 3;
            if((act & 1) != 0 || c.Next == 0) { c.Flags |= 2; }                // TCMPL: with BLOCKACT INT, and at the transaction's end
            if((c.Control >> 1 & 3) == 1) { Tell(c); }
            if((act & 2) != 0)
            {
                if(c.Skip) { c.Skip = false; } else { Suspend(c); return; }
            }
            if(c.Next == 0) { Off(c); }
        }

        private void Suspend(Channel c)
        {
            if(!c.On) { return; }
            c.Suspended = true;
            if(c.Loaded) { Back(c); }
            c.Flags |= 4;
            Update();
        }

        private void Resume(Channel c)
        {
            if(!c.Suspended) { c.Skip = true; return; }
            c.Suspended = c.Error = false;
            c.Flags &= ~4u;
            if(c.Next == 0 && !c.Loaded) { Load(c); }                          // no further block: the fetch fails
        }

        private void Off(Channel c)
        {
            if(c.Loaded) { Back(c); }
            c.On = c.Pend = c.Busy = c.Suspended = c.Loaded = c.Waits = false;
            c.Left = 0;
            c.Turn++;
        }

        private void Sum(uint value, int size)
        {
            for(var i = 0; i < size; i++)
            {
                var b = value >> 8 * i & 0xFF;
                if((crcctrl >> 2 & 3) == 1)                                    // CRC-32, held in its reflected form
                {
                    var s = ~crc ^ b;
                    for(var k = 0; k < 8; k++) { s = (s & 1) != 0 ? s >> 1 ^ 0xEDB88320 : s >> 1; }
                    crc = ~s;
                }
                else
                {
                    crc ^= b << 8;
                    for(var k = 0; k < 8; k++) { crc = (crc & 0x8000) != 0 ? crc << 1 ^ 0x1021 : crc << 1; }
                    crc &= 0xFFFF;
                }
            }
        }

        private uint Bits(Func<Channel, bool> which) { uint v = 0; for(var n = 0; n < Count; n++) { if(which(channels[n])) { v |= 1u << n; } } return v; }

        private uint Read(int at)
        {
            if(!Clocks()) { return 0; }
            var c = channels[id];
            switch(at)
            {
            case 0: return ctrl;
            case 2: return crcctrl;
            case 4: return crcIn;
            case 8: return crc;
            case 0xC: return crc == 0 ? 2u : 0;
            case 0x14: return priority;
            case 0x20:
                for(var n = 0; n < Count; n++)
                {
                    var k = channels[n];
                    if((k.Flags & k.Inten) != 0) { return (uint)n | (k.Flags & 7) << 8 | (k.Error ? 1u << 13 : 0) | (k.Busy ? 1u << 14 : 0) | (k.Pend ? 1u << 15 : 0); }
                }
                return 0;
            case 0x24: return Bits(k => (k.Flags & k.Inten) != 0);
            case 0x28: return Bits(k => k.Busy);
            case 0x2C: return Bits(k => k.Pend);
            case 0x30:                                                        // ACTIVE: the count of the channel in the unit, which its write-back section does not have yet
                uint levels = 0;
                foreach(var k in channels) { if(k.Pend || k.Busy) { levels |= 1u << (int)(k.B >> 5 & 3); } }
                if(active == null) { return levels; }
                var inside = active.Loaded && !active.Suspended;
                return (inside ? active.Left << 16 | 0x8000 : 0) | (uint)Array.IndexOf(channels, active) << 8 | levels;
            case 0x34: return baseAt;
            case 0x38: return backAt;
            case 0x3F: return (uint)id;
            case 0x40: return c.On ? 2u : 0;
            case 0x44: return c.B;
            case 0x4C: case 0x4D: return c.Inten;
            case 0x4E: return c.Flags;
            case 0x4F: return (c.Pend ? 1u : 0) | (c.Busy ? 2u : 0) | (c.Error ? 4u : 0);
            default: return 0;
            }
        }

        private bool Clocks()
        {
            return sys.Clocked(this, 'B', 4) && sys.Clocked(this, 'H', 5);
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!Clocks()) { return; }
            var c = channels[id];
            switch(at)
            {
            case 0:
                if((value & 1) != 0) { if((ctrl & 6) == 0) { Reset(); } return; }
                ctrl = Merge(ctrl, value, mask) & 0xF06;
                if((ctrl & 2) == 0) { foreach(var k in channels) { Off(k); } }
                break;
            case 2:
                crcctrl = Merge(crcctrl, value, mask) & 0x3F0F;
                crc = 0;
                break;
            case 4:
                crcIn = value;
                if((ctrl & 4) != 0 && (crcctrl >> 8 & 0x3F) == 1) { Sum(value, 1 << (int)Math.Min(2, crcctrl & 3)); }
                break;
            case 8: crc = Merge(crc, value, mask); if((crcctrl >> 2 & 3) == 1) { crc = ~Mirror(crc); } break;
            case 0x10: for(var n = 0; n < Count; n++) { if((value >> n & 1) != 0 && channels[n].On) { channels[n].Pend = true; } } break;
            case 0x14:
                priority = Merge(priority, value, mask);
                if((priority & 0x80808080) != 0) { sys.Once("the DMAC's round robin of the SAMD21 is not modelled: the lowest channel goes first"); }
                break;
            case 0x20:
                var which = channels[Math.Min(value & 0xF, Count - 1)];
                which.Flags &= ~(value >> 8 & 7);
                break;
            case 0x34: baseAt = Merge(baseAt, value, mask); break;
            case 0x38: backAt = Merge(backAt, value, mask); break;
            case 0x3F: id = (int)Math.Min(value & 0xF, Count - 1); break;
            case 0x40:
                if((value & 1) != 0) { if(!c.On) { Clear(c); } break; }
                if((value & 2) != 0 && !c.On)
                {
                    c.On = true;
                    c.Next = baseAt + 16u * (uint)id;
                    if(baseAt == 0 || backAt == 0) { sys.Lacks(this, baseAt == 0 ? "text BASEADDR is 0" : "text WRBADDR is 0"); }
                }
                else if((value & 2) == 0) { Off(c); }
                sys.Rewire();
                break;
            case 0x44:
                c.B = Merge(c.B, value, c.On ? mask & 0x03000000 : mask);
                var command = c.B >> 24 & 3;
                c.B &= ~0x03000000u;
                if((mask & 0x03000000) == 0) { break; }
                if(command == 1) { Suspend(c); } else if(command == 2) { Resume(c); }
                break;
            case 0x4C: c.Inten &= ~value; break;
            case 0x4D: c.Inten |= value & 7; break;
            case 0x4E: c.Flags &= ~value; break;
            }
            Serve();
            Update();
        }

        private static uint Mirror(uint v) { uint r = 0; for(var i = 0; i < 32; i++) { r |= (v >> i & 1) << 31 - i; } return r; }

        private void Update() { IRQ.Set(channels.Any(c => (c.Flags & c.Inten) != 0)); }

        private const int Count = 12, Cycles = 4;
        private readonly IMachine machine;
        private readonly SimoraSamSys sys;
        private readonly Channel[] channels = new Channel[Count];
        private Channel active;
        private uint ctrl, crcctrl, baseAt, backAt, crc, crcIn, priority;
        private int id;
        private bool working;
    }

    // The 12-bit ADC (chapter 32): the 20 pins and the chip's own inputs, references, gain, accumulation, correction, scan, window, free running and the start by an
    // event. A conversion takes the time of 32.6.3 and ends in one step with all its samples, each taken at its time. An ideal converter: no noise, no offset and
    // gain error, and the first conversion after a change of the reference is as good as the next.
    public class SimoraSamAdc : SimoraSamUnit
    {
        public SimoraSamAdc(IMachine machine, SimoraSamSys sys)
        {
            this.sys = sys;
            input = new Antmicro.Renode.Peripherals.Analog.SimoraVolts(machine, 20);
            IRQ = new GPIO();
            Registers = new SimoraSamRegs(Read, Write, 0, 1, 1, 1, 2, 1, 3, 1, 4, 2, 8, 1, 0xC, 1, 0x10, 4, 0x14, 1, 0x16, 1, 0x17, 1, 0x18, 1, 0x19, 1, 0x1A, 2, 0x1C, 2, 0x20, 2,
                0x24, 2, 0x26, 2, 0x28, 2, 0x2A, 1);
            work = new LimitTimer(machine.ClockSource, 48000000, this, "simora-samd21-adc", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            work.LimitReached += Done;
            sys.Requests[39] = () => On && (flags & 1) != 0;
            sys.Users[23] = up => { if(up && (regs[0x14] & 1) != 0) { Start(); } };
            sys.Users[24] = up => { if(up && (regs[0x14] & 2) != 0) { work.Enabled = false; Start(); } };
            sys.Woke += () => { if(wants) { wants = false; Start(); } };
        }

        public GPIO IRQ { get; private set; }

        public override void Reset()
        {
            work.Reset();
            work.EventEnabled = true;
            Array.Clear(regs, 0, regs.Length);
            result = inten = flags = 0;
            next = 0;
            wants = false;
            IRQ.Set(false);
        }

        public void SetChannelVoltage(int channel, double volts)
        {
            if(volts > sys.Vdd + 0.05 || volts < -0.05) { this.Log(LogLevel.Warning, "Simora: {0} V on AIN{1} is outside 0..VDDANA ({2} V)", volts, channel, sys.Vdd); }
            input[channel] = volts;
        }

        public void SetChannelSignal(int channel, string path) { input.Follow(channel, path); }

        private bool On { get { return (regs[0] & 2) != 0; } }
        private uint Mux { get { return regs[0x10]; } }

        private double Pin(int n)
        {
            if(!sys.HasPin("AIN" + n)) { sys.Lacks(this, "AIN" + n); return 0; }
            if(n == 0 && sys.DacVolts != null && sys.DacVolts(true) >= 0) { return sys.DacVolts(true); }
            return input[n];
        }

        private double Positive(int n)
        {
            if(n < 20) { return Pin(n); }
            switch(n)
            {
            case 0x18: return sys.Sensor(0) ? 0.667 + 0.0024 * (Temperature - 25) : Off("text the temperature sensor is off (SYSCTRL_VREF.TSEN)");      // table 36-36
            case 0x19: return sys.Sensor(1) ? 1.1 : Off("text the band gap is not led to the ADC (SYSCTRL_VREF.BGOUTEN)");
            case 0x1A: return 1.2 / 4;
            case 0x1B: return sys.Vdd / 4;
            case 0x1C: return sys.DacVolts == null ? 0 : Math.Max(0, sys.DacVolts(false));
            default: return 0;
            }
        }

        public double Temperature { get; set; } = 25;
        private double Off(string what) { sys.Lacks(this, what); return 0; }

        private double Reference()
        {
            switch(regs[1] & 0xF)
            {
            case 0: return 1.0;
            case 1: return sys.Vdd / 1.48;
            case 2: return sys.Vdd / 2;
            case 3: case 4:
                var which = (regs[1] & 0xF) == 3 ? "A" : "B";
                if(!sys.HasPin(which == "A" ? "AIN1" : "AIN4")) { sys.Lacks(this, "VREF" + which); return 0; }
                return input[which == "A" ? 1 : 4];
            default: return 0;
            }
        }

        private void Start()
        {
            if(!On || work.Enabled) { return; }
            var clock = sys.Down && (regs[0] & 4) == 0 ? 0 : sys.Gclk(0x1E, this) / (4 << (int)(regs[4] >> 8 & 7));
            if(clock == 0) { wants = true; return; }
            if(clock > 2.1e6) { sys.Once(string.Format(System.Globalization.CultureInfo.InvariantCulture, "the ADC's clock is {0:0.##} MHz, the data sheet allows 2.1 MHz (table 36-24)", clock / 1e6)); }
            double single = new[] { 1, 1.5, 2, 2.5, 3 }[Gain], free = new[] { 0, 1, 1, 2, 2 }[Gain];
            if(Differs) { single = new[] { 0, 0.5, 1, 1.5, 2 }[Gain]; free = new[] { 0, 0, 1, 1, 2 }[Gain]; }
            var half = (Bits == 16 ? 12 : Bits) / 2.0;
            pause = (half + free + (regs[3] & 0x3F) / 2.0) / clock;
            var first = running ? pause : (1 + half + single + (regs[3] & 0x3F) / 2.0) / clock;
            work.Limit = (ulong)Math.Max(1, Math.Round((first + (Samples - 1) * pause) * 48e6));
            work.ResetValue();
            work.Enabled = true;
        }

        private int Gain { get { var g = (int)(Mux >> 24 & 0xF); return g == 0xF ? 1 : Math.Min(g, 4); } }
        private double Factor { get { var g = (int)(Mux >> 24 & 0xF); return g == 0xF ? 0.5 : 1 << Math.Min(g, 4); } }
        private bool Differs { get { return (regs[4] & 1) != 0; } }
        private int Bits { get { return new[] { 12, 16, 10, 8 }[regs[4] >> 4 & 3]; } }
        private int Samples { get { return 1 << (int)Math.Min(regs[2] & 0xF, 10); } }

        private void Done()
        {
            work.Enabled = false;
            if(!On) { return; }
            int scan = (int)(Mux >> 16 & 0xF), plus = (int)(Mux & 0x1F) + (scan > 0 ? next : 0), minus = (int)(Mux >> 8 & 0x1F);
            if(scan > 0) { next = next >= scan ? 0 : next + 1; }
            double reference = Reference();
            long sum = 0;
            var now = input.Now;
            for(var i = 0; i < Samples; i++)
            {
                input.When = Math.Max(0, now - (Samples - i) * pause * 1e9);
                var volts = Positive(plus) - (minus < 8 ? Pin(minus) : 0);
                var ratio = reference <= 0 ? 0 : volts * Factor / reference;
                sum += Differs ? (long)Math.Max(-2048, Math.Min(2047, Math.Floor(ratio * 2048 + 1e-9))) : (long)Math.Max(0, Math.Min(4095, Math.Floor(ratio * 4096 + 1e-9)));
            }
            input.When = -1;
            if((regs[4] & 8) != 0) { sum = (long)Math.Floor((sum - Signed(regs[0x26], 12)) * (regs[0x24] & 0xFFF) / 2048.0); }
            if(Bits == 16) { sum >>= Math.Max(0, (int)Math.Min(regs[2] & 0xF, 10) - 4) + (int)(regs[2] >> 4 & 7); }
            else
            {
                if(Samples > 1) { sys.Once("the ADC collects " + Samples + " samples, for which the data sheet asks the 16-bit RESSEL (32.6.6)"); }
                sum >>= 12 - Bits;
            }
            if((flags & 1) != 0) { flags |= 2; }
            result = (uint)(((regs[4] & 2) != 0 && Bits < 16 ? sum << 16 - Bits : sum) & 0xFFFF);
            flags |= 1;
            long low = Differs ? Signed(regs[0x1C], Bits) : regs[0x1C] & (1u << Bits) - 1, high = Differs ? Signed(regs[0x20], Bits) : regs[0x20] & (1u << Bits) - 1;
            var inside = sum > low && sum < high;
            var mode = regs[8] & 7;
            if(mode == 1 && sum > low || mode == 2 && sum < high || mode == 3 && inside || mode == 4 && !inside)
            {
                flags |= 4;
                if((regs[0x14] & 0x20) != 0) { sys.Happens(67); }
            }
            if((regs[0x14] & 0x10) != 0) { sys.Happens(66); }
            Update();
            if((regs[4] & 4) != 0) { running = true; Start(); running = false; }
        }

        private static long Signed(uint value, int bits) { var v = (long)(value & (1u << bits) - 1); return v >> bits - 1 != 0 ? v - (1L << bits) : v; }

        private void Update() { IRQ.Set((flags & inten) != 0); sys.Ask(); }

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'C', 16)) { return 0; }
            switch(at)
            {
            case 0x0C: case 0x19: return 0;
            case 0x16: case 0x17: return inten;
            case 0x18: return flags;
            case 0x1A: flags &= ~1u; Update(); return result;
            default: return regs[at];
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'C', 16)) { return; }
            switch(at)
            {
            case 0:
                if((value & 1) != 0) { Reset(); return; }
                if((value & 2) == 0) { work.Enabled = false; wants = false; }
                regs[0] = value & 6;
                break;
            case 0x0C:
                if((value & 1) != 0) { work.Enabled = false; }
                if((value & 2) != 0) { Start(); }
                break;
            case 0x16: inten &= ~value; break;
            case 0x17: inten |= value & 0xF; break;
            case 0x18: flags &= ~value; break;
            case 0x19: case 0x1A: break;
            case 0x10:
                var was = regs[0x10];
                regs[0x10] = Merge(was, value, mask);
                if(((was ^ regs[0x10]) & 0x000F001F) != 0) { next = (int)(regs[0x10] >> 20 & 0xF); }
                break;
            default: regs[at] = Merge(regs[at], value, mask); break;
            }
            if(at < 0x16) { flags |= 8; }                                      // SYNCRDY
            Update();
        }

        private readonly SimoraSamSys sys;
        private readonly Antmicro.Renode.Peripherals.Analog.SimoraVolts input;
        private readonly LimitTimer work;
        private readonly uint[] regs = new uint[0x2B];
        private uint result, inten, flags;
        private double pause;
        private int next;
        private bool running, wants;
    }

    // The 10-bit DAC on PA2 (chapter 34): DATA / 0x3FF of its reference, at once; DATABUF goes to DATA at an event.
    public class SimoraSamDac : SimoraSamUnit
    {
        public SimoraSamDac(IMachine machine, SimoraSamSys sys)
        {
            this.machine = machine;
            this.sys = sys;
            IRQ = new GPIO();
            Registers = new SimoraSamRegs(Read, Write, 0, 1, 1, 1, 2, 1, 4, 1, 5, 1, 6, 1, 7, 1, 8, 2, 0xC, 2);
            sys.DacVolts = At;
            sys.Requests[40] = () => On && !full && (evctrl & 1) != 0;
            sys.Users[27] = up =>
            {
                if(!up || !On || (evctrl & 1) == 0 || sys.Gclk(0x21, this) == 0) { return; }
                if(!full) { flags |= 1; } else { data = buffer; full = false; flags |= 2; if((evctrl & 2) != 0) { sys.Happens(71); } }
                Update();
            };
        }

        public GPIO IRQ { get; private set; }
        public double Volts { get { return Math.Max(0, At(true)); } }          // on the pin

        public override void Reset()
        {
            ctrla = ctrlb = evctrl = data = buffer = inten = flags = 0;
            full = false;
            IRQ.Set(false);
        }

        private bool On { get { return (ctrla & 2) != 0; } }

        private double At(bool pin)                                            // -1: nothing comes out
        {
            if(!On || sys.Gclk(0x21, this) == 0 || pin && ((ctrlb & 1) == 0 || !sys.HasPin("AIN0"))) { return -1; }
            var value = (ctrlb & 4) != 0 ? data >> 6 : data & 0x3FF;
            return value / 1023.0 * ((ctrlb >> 6 & 3) == 0 ? 1.0 : sys.Vdd);
        }

        private void Update() { IRQ.Set((flags & inten) != 0); sys.Ask(); Tell(); }

        public void Listen(string file) { path = file; }                       // each new voltage of the pin as "<mV> <seconds>", read by renode.py

        private void Tell()
        {
            var mv = path == null ? told : (int)Math.Round(Math.Max(0, At(true)) * 1000);
            if(mv == told) { return; }
            told = mv;
            if(writer == null) { writer = new System.IO.StreamWriter(path, true) { AutoFlush = true }; }
            writer.WriteLine(string.Format(System.Globalization.CultureInfo.InvariantCulture, "{0} {1:F9}", mv, machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds));
        }

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'C', 18)) { return 0; }
            switch(at)
            {
            case 0: return ctrla;
            case 1: return ctrlb;
            case 2: return evctrl;
            case 4: case 5: return inten;
            case 6: return flags;
            case 8: return data;
            case 0xC: return buffer;
            default: return 0;
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'C', 18)) { return; }
            switch(at)
            {
            case 0:
                if((value & 1) != 0) { Reset(); return; }
                ctrla = value & 6;
                if(On) { sys.Gclk(0x21, this); }
                break;
            case 1:
                ctrlb = value & 0xDF;
                if((ctrlb >> 6 & 3) == 2) { sys.Once("the DAC's external reference (VREFP) is taken as VDDANA"); }
                break;
            case 2: evctrl = value & 3; break;
            case 4: inten &= ~value; break;
            case 5: inten |= value & 7; break;
            case 6: flags &= ~value; break;
            case 8: data = Merge(data, value, mask); break;
            case 0xC: buffer = Merge(buffer, value, mask); full = true; flags &= ~2u; break;
            }
            if(at == 0 || at == 8 || at == 0xC) { flags |= 4; }
            Update();
        }

        private readonly IMachine machine;
        private readonly SimoraSamSys sys;
        private string path;
        private int told = -1;
        [Antmicro.Migrant.Transient]
        private System.IO.StreamWriter writer;
        private uint ctrla, ctrlb, evctrl, data, buffer, inten, flags;
        private bool full;
    }
}
