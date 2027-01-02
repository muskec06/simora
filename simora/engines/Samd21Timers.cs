// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the SAM D21's watchdog (data sheet, chapter 17) and real-time counter (chapter 18). A part of Samd21.cs: renode.py adds it there.
// Registers are synchronised at once. Not modelled: the RTC's periodic events and its frequency correction (said once).
namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    using System;
    using System.Collections.Generic;
    using System.Linq;
    using Antmicro.Renode.Core;
    using Antmicro.Renode.Logging;
    using Antmicro.Renode.Peripherals.Timers;
    using Antmicro.Renode.Time;

    public class SimoraSamWdt : SimoraSamUnit
    {
        public SimoraSamWdt(IMachine machine, SimoraSamSys sys)
        {
            this.sys = sys;
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 32768, this, "simora-samd21-wdt", 1, Direction.Ascending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += Reached;
            Registers = new SimoraSamRegs(Read, Write).Many(0, 1, 9);
            sys.ClocksChanged += () => Rate(true);
            Load();
        }

        public GPIO IRQ { get; private set; }

        public override void Reset() { Load(); }

        private void Load()                                   // from the user row
        {
            uint low = sys.Fuse(0), high = sys.Fuse(1);
            ctrl = (low >> 25 & 1) << 1 | (low >> 26 & 1) << 7 | (high >> 7 & 1) << 2;
            config = low >> 27 & 0xF | ((low >> 31) | (high & 7) << 1) << 4;
            early = high >> 3 & 0xF;
            inten = flag = 0;
            IRQ.Set(false);
            Start();
        }

        private bool On { get { return (ctrl & 0x82) != 0; } }
        private static ulong Cycles(uint n) { return 8ul << (int)Math.Min(n, 11); }
        private ulong Closed { get { return (ctrl & 4) != 0 ? Cycles(config >> 4) : 0; } }
        private ulong Whole { get { return Closed + Cycles(config & 0xF); } }

        private void Start()
        {
            timer.Enabled = false;
            told = false;
            at = 0;
            if(On) { Next(); }
        }

        private void Next()
        {
            var warn = Cycles(early);
            target = !told && warn < Whole && warn > at ? warn : Whole;
            timer.Value = 0;
            timer.Limit = Math.Max(1, target - at);
            Rate(false);
        }

        private void Rate(bool tell)
        {
            if(!On) { timer.Enabled = false; return; }
            var hz = sys.Gclk(3, tell ? null : this);
            if(hz >= 1) { timer.Frequency = (ulong)Math.Round(hz); }
            timer.Enabled = hz >= 1;
        }

        private void Reached()
        {
            timer.Enabled = false;
            at = target;
            if(at >= Whole) { sys.Restart(SimoraSamSys.WatchdogReset); return; }
            told = true;
            flag = 1;
            IRQ.Set((inten & flag) != 0);
            Next();
        }

        private uint Read(int offset)
        {
            if(!sys.Clocked(this, 'A', 4)) { return 0; }
            switch(offset)
            {
            case 0: return ctrl;
            case 1: return config;
            case 2: return early;
            case 4: case 5: return inten;
            case 6: return flag;
            default: return 0;
            }
        }

        private void Write(int offset, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'A', 4)) { return; }
            switch(offset)
            {
            case 0:
                if((ctrl & 0x80) != 0) { return; }
                var was = On;
                ctrl = (ctrl & 2) != 0 ? (ctrl & 4) | (value & 0x82) : value & 0x86;
                if(was != On) { Start(); }
                break;
            case 1: if(!On) { config = value; } break;
            case 2: if(!On) { early = value & 0xF; } break;
            case 4: inten &= ~value; break;
            case 5: inten |= value & 1; break;
            case 6: flag &= ~value; break;
            case 8:
                if(!On) { return; }
                if(value != 0xA5 || at + timer.Value < Closed)
                {
                    this.Log(LogLevel.Warning, "Simora: the watchdog restarts the chip: {0}", value != 0xA5 ? string.Format("CLEAR got 0x{0:X2}", value) : "cleared in its closed window");
                    sys.Restart(SimoraSamSys.WatchdogReset);
                    return;
                }
                Start();
                break;
            }
            IRQ.Set((inten & flag) != 0);
        }

        private readonly SimoraSamSys sys;
        private readonly LimitTimer timer;
        private uint ctrl, config, early, inten, flag;
        private ulong at, target;
        private bool told;
    }

    // The real-time counter: 32 bits, 16 bits with a period, or a calendar. Only a loss of the supply resets it (18.5.2).
    public class SimoraSamRtc : SimoraSamUnit
    {
        public SimoraSamRtc(IMachine machine, SimoraSamSys sys)
        {
            this.sys = sys;
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 32768, this, "simora-samd21-rtc", 1, Direction.Ascending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += () => { var n = step; step = 0; timer.Enabled = false; Arrive(n); Next(); };
            Registers = new SimoraSamRegs(Read, Write, 0, 2, 2, 2, 4, 2, 6, 1, 7, 1, 8, 1, 0xA, 1, 0xB, 1, 0xC, 1, 0x10, 4, 0x14, 2, 0x18, 4, 0x1C, 1);
            sys.ClocksChanged += () => { Hold(); Next(); };
        }

        public GPIO IRQ { get; private set; }

        public override void Reset()
        {
            if(sys.Powered) { Clear(); }
        }

        private void Clear()
        {
            timer.Enabled = false;
            ctrl = evctrl = inten = flags = count = period = mask = step = 0;
            compare[0] = compare[1] = 0;
            IRQ.Set(false);
        }

        private int Mode { get { return (int)(ctrl >> 2 & 3); } }
        private bool On { get { return (ctrl & 2) != 0; } }
        private bool Clears { get { return Mode != 1 && (ctrl & 0x80) != 0; } }

        private double Rate { get { return On ? sys.Gclk(4, this) / (1 << (int)Math.Min(ctrl >> 8 & 0xF, 10)) : 0; } }

        private void Hold()                                   // what was counted since the last step
        {
            if(step == 0) { return; }
            timer.Enabled = false;
            var n = (uint)timer.Value;
            step = 0;
            if(n > 0) { Arrive(n); }
        }

        private void Next()                                   // to the next count at which something happens
        {
            var hz = Rate;
            if(hz < 0.01) { return; }
            ulong n = 0x80000000;
            if(Mode == 2) { n = 1; }
            else
            {
                ulong top = Mode == 1 ? Math.Max(1, period) : 0xFFFFFFFF;
                n = Math.Min(n, top - Math.Min(count, top) + 1);
                for(var i = 0; i < (Mode == 1 ? 2 : 1); i++) { if(compare[i] >= count) { n = Math.Min(n, (ulong)compare[i] - count + 1); } }
            }
            step = (uint)n;
            var scale = hz < 1000 ? 1000ul : 1;              // a rate below 1 Hz, and parts of a count
            timer.Frequency = (ulong)Math.Round(hz * scale);
            timer.Divider = scale;
            timer.Value = 0;
            timer.Limit = n;
            timer.Enabled = true;
        }

        private void Arrive(uint n)
        {
            uint set = 0;
            if(Mode == 2)
            {
                for(; n > 0; n--)
                {
                    if(Matches())
                    {
                        set |= 1;
                        if(Clears) { set |= 0x80; count = 1u << 17 | 1u << 22; continue; }
                    }
                    if(Second()) { set |= 0x80; }
                }
            }
            else
            {
                var old = count;
                count += n;
                for(var i = 0; i < (Mode == 1 ? 2 : 1); i++) { if(compare[i] >= old && compare[i] - old < n) { set |= 1u << i; if(Clears) { set |= 0x80; count = 0; } } }
                if(Mode == 1 && old + (ulong)n > Math.Max(1, period) || Mode == 0 && old + (ulong)n > 0xFFFFFFFF) { set |= 0x80; count = 0; }
            }
            if(set == 0) { return; }
            flags |= set;
            if((evctrl & 0x8000) != 0 && (set & 0x80) != 0) { sys.Happens(3); }
            for(var i = 0; i < 2; i++) { if((evctrl >> 8 + i & 1) != 0 && (set >> i & 1) != 0) { sys.Happens(1 + i); } }
            IRQ.Set((flags & inten) != 0);
        }

        private bool Matches()
        {
            uint[] fields = { 0, 0x3F, 0xFFF, 0x1FFFF, 0x3FFFFF, 0x3FFFFFF, 0xFFFFFFFF, 0 };
            var which = fields[mask & 7];
            return which != 0 && ((count ^ compare[0]) & which) == 0;
        }

        private bool Second()                                 // CLOCK: seconds 5:0, minutes 11:6, hours 16:12 (12-hour: bit 16 is PM), day 21:17, month 25:22, year 31:26
        {
            uint s = count & 0x3F, m = count >> 6 & 0x3F, h = count >> 12 & 0x1F, d = count >> 17 & 0x1F, mon = count >> 22 & 0xF, y = count >> 26;
            var over = false;
            if(++s >= 60)
            {
                s = 0;
                if(++m >= 60)
                {
                    m = 0;
                    var day = false;
                    if((ctrl & 0x40) == 0) { day = ++h >= 24; if(day) { h = 0; } }
                    else
                    {
                        uint pm = h & 0x10, hour = (h & 0xF) % 12 + 1;
                        if(hour == 12) { day = pm != 0; pm ^= 0x10; }
                        h = hour | pm;
                    }
                    if(day)
                    {
                        var days = mon == 2 ? (y % 4 == 0 ? 29u : 28u) : mon == 4 || mon == 6 || mon == 9 || mon == 11 ? 30u : 31u;
                        if(++d > days) { d = 1; if(++mon > 12) { mon = 1; y = (y + 1) & 0x3F; over = y == 0; } }
                    }
                }
            }
            count = s | m << 6 | h << 12 | d << 17 | mon << 22 | y << 26;
            return over;
        }

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'A', 5)) { return 0; }
            switch(at)
            {
            case 0x00: return ctrl;
            case 0x04: return evctrl;
            case 0x06: case 0x07: return inten;
            case 0x08: return flags;
            case 0x0A: return On && Rate == 0 ? 0x80u : 0;
            case 0x10: sys.Sync(); Hold(); Next(); return Mode == 1 ? count & 0xFFFF : count;
            case 0x14: return period;
            case 0x18: return Mode == 1 ? compare[0] | compare[1] << 16 : compare[0];
            case 0x1C: return mask;
            default: return 0;
            }
        }

        private void Write(int at, uint value, uint bits)
        {
            if(!sys.Clocked(this, 'A', 5)) { return; }
            if(at != 2) { sys.Sync(); Hold(); }
            switch(at)
            {
            case 0x00:
                if((value & 1) != 0) { Clear(); break; }
                ctrl = Merge(ctrl, value, On ? bits & 2 : bits) & 0xFCE;
                if(On && Mode == 2 && count == 0) { count = 1u << 17 | 1u << 22; }
                break;
            case 0x04:
                evctrl = Merge(evctrl, value, bits);
                if((evctrl & 0xFF) != 0) { sys.Once("the RTC's periodic events of the SAMD21 are not modelled"); }
                break;
            case 0x06: inten &= ~value; break;
            case 0x07: inten |= value & 0xC3; break;
            case 0x08: flags &= ~value; break;
            case 0x0C: if(value != 0) { sys.Once("the RTC's frequency correction of the SAMD21 is not modelled"); } break;
            case 0x10: count = Merge(count, value, bits); break;
            case 0x14: period = Merge(period, value, bits); break;
            case 0x18:
                if(Mode == 1) { var both = Merge(compare[0] | compare[1] << 16, value, bits); compare[0] = both & 0xFFFF; compare[1] = both >> 16; }
                else { compare[0] = Merge(compare[0], value, bits); }
                break;
            case 0x1C: mask = value & 7; break;
            }
            if(at >= 0x10 || at == 0) { flags |= 0x40; }                                     // SYNCRDY
            IRQ.Set((flags & inten) != 0);
            if(at != 2) { Next(); }
        }

        private readonly SimoraSamSys sys;
        private readonly LimitTimer timer;
        private readonly uint[] compare = new uint[2];
        private uint ctrl, evctrl, inten, flags, count, period, mask, step;
    }
}
