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
            sys.ClocksChanged += () => { quiet = true; Hold(); Next(); quiet = false; };      // a reset stops its clock for the moment until the firmware has set it up again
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
        private bool quiet;
        private bool Clears { get { return Mode != 1 && (ctrl & 0x80) != 0; } }

        private double Rate { get { return On ? sys.Gclk(4, quiet ? null : this) / (1 << (int)Math.Min(ctrl >> 8 & 0xF, 10)) : 0; } }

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

    // What TC and TCC share: a counter that runs up, down or both ways, compares, makes waveforms, captures and takes events. It goes from one point at which something
    // happens to the next; while nobody looks (no interrupt, event, DMA channel, connected pin) it only notes when it began and is caught up with when it is read.
    public abstract class SimoraSamCounter : SimoraSamUnit
    {
        protected SimoraSamCounter(IMachine machine, SimoraSamSys sys, int clock, int apb, int channels, int outputs, string unit)
        {
            this.sys = sys;
            this.clock = clock;
            this.apb = apb;
            this.unit = unit;
            Cc = new long[channels];
            Wave = new bool[channels];
            Fresh = new bool[channels];
            shown = new int[outputs];
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 48000000, this, "simora-samd21-" + unit, 1, Direction.Ascending, false, WorkMode.Periodic, true, false, 1);
            timer.LimitReached += () =>                       // the timer goes on from 0: only what differs is set, as each change costs Renode time
            {
                var n = step;
                step = 0;
                Advance(n);
                Next(true);
            };
            sys.ClocksChanged += Again;
            sys.WentDown += Again;
            sys.Woke += Again;
            sys.PinsChanged += () => { for(var x = 0; x < outputs; x++) { shown[x] = -1; } if(On) { Again(); Show(); } };
            sys.Rewired += () => { if(On) { Again(); } };
            sys.Looks += () => { if(On && Shape >= 0 && Enumerable.Range(0, outputs).Any(x => sys.On(unit + "." + x).Any())) { Again(); } };
        }

        public GPIO IRQ { get; private set; }

        protected abstract bool On { get; }
        protected abstract bool Standby { get; }
        protected abstract int Prescaler { get; }
        protected abstract int Shape { get; }                 // 0 toggles at a match, 1 the same with CC0 as the top, 2 one slope, 3 one slope with CC0 as the top, 4 to 7 two slopes
        protected abstract long Top { get; }
        protected abstract long Max { get; }
        protected abstract bool Back { get; }                 // counts down
        protected abstract bool OneShot { get; }
        protected abstract bool Watched { get; }              // an interrupt or an event output is on
        protected abstract bool ByEvents { get; }             // the steps are events, not clocks
        protected abstract bool Capture(int channel);
        protected abstract bool Output(int x);
        protected abstract void Overflowed(bool update, bool flag);
        protected abstract void Matched(int channel);

        protected bool Double { get { return Shape >= 4; } }
        private long Limit { get { return Count > Top ? Max : Top; } }
        private double Rate { get { return !On || !Running || ByEvents || sys.Down && !Standby ? 0 : sys.Gclk(clock, this) / Prescaler; } }

        protected bool Level(int i)                           // of a channel's waveform
        {
            switch(Shape)
            {
            case 0: return Wave[i];
            case 1: return Wave[i];
            case 2: case 3: return Back ? Count <= Cc[i] && Count > Bottom : Count < Cc[i];
            case 4:
                var half = Cc.Length / 2;
                return !falling ? Count >= Cc[i % half] : Count > Cc[i % half + half];
            default: return falling ? Count > Cc[i] : Count >= Cc[i];
            }
        }

        protected virtual long Bottom { get { return -1; } }

        protected void Again() { Hold(); Next(); }

        protected void Hold()                                 // what was counted since the last step
        {
            if(step == 0) { return; }
            timer.Enabled = false;
            var n = (long)timer.Value;
            step = 0;
            if(n > 0) { Advance(n); }
        }

        protected void Next(bool goes = false)                // goes: the timer runs and has just begun again
        {
            if(step != 0) { return; }
            var hz = Rate;
            if(hz < 0.01) { timer.Enabled = false; return; }
            var carried = Enumerable.Range(0, shown.Length).Where(x => sys.On(unit + "." + x).Any()).ToArray();
            var cares = Watched || sys.DmaWants(trigger, Cc.Length) || carried.Any(x => sys.Heard(unit + "." + x));
            var n = cares ? Distance() : carried.Length > 0 ? Math.Max(Cycle, Distance()) : Math.Max(Distance(), 0x40000000);
            n = Math.Min(n, 0x7FFFFFFF);
            step = n;
            var scale = hz < 1000 ? 1000ul : 1;
            if(rate != hz) { rate = hz; timer.Frequency = (ulong)Math.Round(hz * scale); timer.Divider = scale; }
            if(!goes) { timer.Value = 0; }
            if(timer.Limit != (ulong)n) { timer.Limit = (ulong)n; }
            if(!goes) { timer.Enabled = true; }
        }

        private long Cycle { get { return Math.Max(1, Double ? 2 * Top : Top + 1); } }

        private long Distance()                               // clocks to the next point
        {
            var down = Double ? falling : Back;
            var n = Double ? (down ? Count : Math.Max(0, Top - Count)) : down ? Count + 1 : Limit - Count + 1;
            for(var i = 0; i < Cc.Length; i++)
            {
                if(Capture(i)) { continue; }
                var d = down ? Count - Cc[i] : Cc[i] - Count;
                if(d > 0 && d < n) { n = d; }
            }
            return Math.Max(n, 1);
        }

        private void Advance(long n)
        {
            if(n > 6 * Cycle && Count <= Top)                 // whole cycles that change nothing but flags: two are gone through, an even number is left out
            {
                n = n % (2 * Cycle) + 4 * Cycle;
            }
            while(n > 0 && Running)
            {
                var d = Math.Min(n, Distance());
                n -= d;
                Move(d);
            }
            Flagged();
        }

        protected void Move(long d)
        {
            var wrapped = false;
            if(Double)
            {
                if(!falling)
                {
                    Count = Math.Min(Count + d, Math.Max(Top, Count));
                    if(Count >= Top) { Count = Top; falling = true; Overflowed(Shape == 6, Shape >= 6); }
                }
                else
                {
                    Count = Math.Max(0, Count - d);
                    if(Count == 0) { falling = false; wrapped = true; Overflowed(true, Shape != 7); }
                }
            }
            else if(Back)
            {
                if(d > Count) { Count = Top; wrapped = true; } else { Count -= d; }
            }
            else
            {
                if(Count + d > Limit) { Count = 0; wrapped = true; } else { Count += d; }
            }
            if(wrapped && !Double)
            {
                if(Shape == 1) { Wave[0] = !Wave[0]; }
                Overflowed(true, true);
                if(Back) { Count = Top; }
            }
            if(wrapped && OneShot) { Halt(); }
            for(var i = 0; i < Cc.Length; i++)
            {
                if(Cc[i] != Count || Capture(i)) { continue; }
                if(Shape == 0 || Shape == 1 && i > 0) { Wave[i] = !Wave[i]; }
                Matched(i);
            }
            Show();
        }

        protected void Halt() { Running = false; Show(); }

        protected void Restart()                              // the retrigger command or event
        {
            if(Running) { Count = Back && !Double ? Top : 0; falling = false; Overflowed(true, false); }
            Running = true;
            Show();
        }

        protected void Begin(bool waits)                      // ENABLE
        {
            Running = !waits;
            falling = false;
            for(var i = 0; i < Wave.Length; i++) { Wave[i] = false; }
            for(var x = 0; x < shown.Length; x++) { shown[x] = -1; }
            Again();
            Show();
        }

        protected void Show()
        {
            for(var x = 0; x < shown.Length; x++)
            {
                var level = Output(x) ? 1 : 0;
                if(level == shown[x]) { continue; }
                shown[x] = level;
                sys.Drive(unit + "." + x, level == 1);
            }
        }

        protected abstract void Flagged();

        protected void Zero()
        {
            timer.Enabled = false;
            step = 0;
            Count = 0;
            Running = falling = false;
            Array.Clear(Cc, 0, Cc.Length);
            Array.Clear(Wave, 0, Wave.Length);
            Array.Clear(Fresh, 0, Fresh.Length);
            for(var x = 0; x < shown.Length; x++) { shown[x] = -1; }
            IRQ.Set(false);
        }

        protected bool Ready { get { return sys.Gclk(clock) > 0 || !sys.Strict; } }

        protected readonly SimoraSamSys sys;
        protected readonly string unit;
        protected readonly int apb;
        protected readonly long[] Cc;
        protected readonly bool[] Wave, Fresh;                // Fresh: a capture that nobody has read
        protected long Count;
        protected bool Running, falling;
        protected int trigger;                                // the DMA trigger of the overflow; the channels' follow
        private readonly LimitTimer timer;
        private readonly int clock;
        private readonly int[] shown;
        private long step;
        private double rate;
    }

    // TC3 to TC7 (chapter 29): 8, 16 and, in pairs, 32 bits. Reading COUNT without a read request stalls the bus on the chip and gives the right value; so here.
    public class SimoraSamTc : SimoraSamCounter
    {
        public SimoraSamTc(IMachine machine, SimoraSamSys sys, int number)
            : base(machine, sys, number == 3 ? 0x1B : number < 6 ? 0x1C : 0x1D, 8 + number, 2, 2, "TC" + number)
        {
            this.number = number;
            trigger = 24 + 3 * (number - 3);
            Registers = new SimoraSamRegs(Read, Write, 0, 2, 2, 2, 4, 1, 5, 1, 6, 1, 8, 1, 0xA, 2, 0xC, 1, 0xD, 1, 0xE, 1, 0xF, 1, 0x10, 4, 0x14, 1, 0x18, 4, 0x1C, 4);
            for(var i = 0; i < 2; i++) { var n = i; sys.Requests[trigger + 1 + n] = () => Capture(n) && Fresh[n]; }
            sys.Users[18 + number - 3] = Event;
        }

        public override void Reset()
        {
            Zero();
            if(Wide) { sys.Slaves.Remove(number + 1); }
            ctrla = ctrlb = ctrlc = evctrl = inten = flags = 0;
            period = 0xFF;
            waits = false;
        }

        protected override bool On { get { return (ctrla & 2) != 0 && !Slave; } }
        protected override bool Standby { get { return (ctrla & 0x800) != 0; } }
        protected override int Prescaler { get { return Divider(ctrla >> 8 & 7); } }
        protected override int Shape { get { return (int)(ctrla >> 5 & 3); } }
        protected override long Top { get { return (Shape & 1) != 0 ? Cc[0] : Mode == 1 ? period : Max; } }
        protected override long Max { get { return Mode == 1 ? 0xFF : Mode == 2 ? 0xFFFFFFFF : 0xFFFF; } }
        protected override bool Back { get { return (ctrlb & 1) != 0; } }
        protected override bool OneShot { get { return (ctrlb & 4) != 0; } }
        protected override bool Watched { get { return (inten & 0x33) != 0 || (evctrl & 0x3100) != 0; } }
        protected override bool ByEvents { get { return Act == 2; } }
        protected override bool Capture(int n) { return (ctrlc >> 4 + n & 1) != 0; }
        protected override bool Output(int x) { return On && ((Running && Level(x)) ^ (ctrlc >> x & 1) != 0); }

        public static int Divider(uint code) { return new[] { 1, 2, 4, 8, 16, 64, 256, 1024 }[code]; }

        private int Mode { get { return (int)(ctrla >> 2 & 3); } }
        private bool Wide { get { return Mode == 2; } }
        private bool Slave { get { return sys.Slaves.Contains(number); } }
        private int Act { get { return (evctrl & 0x20) != 0 ? (int)(evctrl & 7) : 0; } }

        protected override void Overflowed(bool update, bool flag)
        {
            if(!flag) { return; }
            flags |= 1;
            if((evctrl & 0x100) != 0) { sys.Happens(51 + 3 * (number - 3)); }
            sys.Strike(trigger);
        }

        protected override void Matched(int n)
        {
            flags |= 0x10u << n;
            if((evctrl >> 12 + n & 1) != 0) { sys.Happens(52 + 3 * (number - 3) + n); }
            sys.Strike(trigger + 1 + n);
        }

        protected override void Flagged() { IRQ.Set((flags & inten) != 0); }

        private void Event(bool up)
        {
            if((evctrl & 0x20) == 0 || !On) { return; }
            if((evctrl & 0x10) != 0) { up = !up; }
            sys.Sync();
            Hold();
            switch(Act)
            {
            case 0: if(up) { Catch(0); Catch(1); } break;
            case 1: if(up) { Restart(); } break;
            case 2: if(up && Running) { Move(1); } break;
            case 3: if(up) { Running = true; } break;
            case 5: case 6:                                   // PPW: the period to CC0, the pulse to CC1; PWP the other way round
                if(up) { Catch(Act == 5 ? 0 : 1); Count = 0; } else { Catch(Act == 5 ? 1 : 0); }
                break;
            }
            Flagged();
            sys.Ask();
            Next();
        }

        private void Catch(int n)
        {
            if(!Capture(n)) { return; }
            if((flags >> 4 + n & 1) != 0) { flags |= 2; }
            Cc[n] = Count;
            Fresh[n] = true;
            flags |= 0x10u << n;
            if((evctrl >> 12 + n & 1) != 0) { sys.Happens(52 + 3 * (number - 3) + n); }
        }

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'C', apb)) { return 0; }
            if(at >= 0xE) { sys.Sync(); Again(); }
            switch(at)
            {
            case 0: return ctrla;
            case 4: case 5: return ctrlb;
            case 6: return ctrlc;
            case 0xA: return evctrl;
            case 0xC: case 0xD: return inten;
            case 0xE: return flags;
            case 0xF: return (Running ? 0u : 8u) | (Slave ? 0x10u : 0) | (waits && !Ready ? 0x80u : 0);
            case 0x10: return (uint)Count;
            case 0x14: return (uint)period;
            case 0x18:
                Taken(0, Registers.Mask & (Mode == 1 ? 0xFFu : Mode == 0 ? 0xFFFFu : 0xFFFFFFFF));
                if(Mode != 2) { Taken(1, Registers.Mask & (Mode == 1 ? 0xFF00u : 0xFFFF0000u)); }
                return Mode == 2 ? (uint)Cc[0] : Mode == 1 ? (uint)(Cc[0] | Cc[1] << 8) : (uint)(Cc[0] | Cc[1] << 16);
            case 0x1C: if(Mode != 2) { return 0; } Taken(1, 1); return (uint)Cc[1];
            default: return 0;
            }
        }

        private void Taken(int n, uint read) { if(read != 0 && Fresh[n]) { Fresh[n] = false; flags &= ~(0x10u << n); Flagged(); } }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'C', apb)) { return; }
            if(Slave) { sys.Lacks(this, "text it is the upper half of the 32-bit TC" + (number - 1) + " and takes no writes"); return; }
            sys.Sync();
            Hold();
            switch(at)
            {
            case 0:
                if((value & 1) != 0) { Reset(); return; }
                var was = ctrla;
                ctrla = Merge(ctrla, value, On ? mask & 2 : mask) & 0x3F6E;
                if(Wide)
                {
                    if(number % 2 == 1 || number == 7) { sys.Lacks(this, "text only TC4 and TC6 have a partner for 32 bits"); ctrla &= ~0xCu; }
                    else if(!sys.Clocked(this, 'C', apb + 1)) { }
                    else { sys.Slaves.Add(number + 1); }
                }
                else { sys.Slaves.Remove(number + 1); }
                if((was & 2) == 0 && On) { Begin(Act == 1 || Act == 3); } else if((was & 2) != 0 && !On) { Running = false; Show(); }
                break;
            case 4: ctrlb &= ~value; break;
            case 5:
                ctrlb |= value & 5;
                if((value >> 6 & 3) == 1) { Restart(); } else if((value >> 6 & 3) == 2) { Halt(); }
                break;
            case 6: ctrlc = value & 0x33; break;
            case 0xA: evctrl = Merge(evctrl, value, mask) & 0x3137; break;
            case 0xC: inten &= ~value; break;
            case 0xD: inten |= value & 0x3B; break;
            case 0xE: flags &= ~value; break;
            case 0x10: Count = Merge((uint)Count, value, mask) & Max; break;
            case 0x14: period = value; break;
            case 0x18:
                if(Mode == 2) { Cc[0] = Merge((uint)Cc[0], value, mask); break; }
                int w = Mode == 1 ? 8 : 16;
                var both = Merge((uint)(Cc[0] | Cc[1] << w), value, mask);
                Cc[0] = both & Max;
                Cc[1] = both >> w & Max;
                break;
            case 0x1C: if(Mode == 2) { Cc[1] = Merge((uint)Cc[1], value, mask); } break;
            }
            if(at != 0xE && at != 0xC && at != 0xD) { waits = true; flags |= 8; }
            Flagged();
            Show();
            Next();
        }

        private readonly int number;
        private uint ctrla, ctrlb, ctrlc, evctrl, inten, flags;
        private long period;
        private bool waits;
    }

    // TCC0 to TCC2 (chapter 30): 24, 24 and 16 bits with 4, 2 and 2 channels and buffers; waveforms on up to 8 outputs, pattern, inversion, captures, faults by an event.
    // Left out, and said once when they are asked for: dead time, swap, RAMP2, dithering, recoverable faults, circular buffers. COUNT is strict: it is what the last
    // READSYNC command brought (30.8.4).
    public class SimoraSamTcc : SimoraSamCounter
    {
        public SimoraSamTcc(IMachine machine, SimoraSamSys sys, int number)
            : base(machine, sys, number == 2 ? 0x1B : 0x1A, 8 + number, number == 0 ? 4 : 2, 8 >> number, "TCC" + number)
        {
            this.number = number;
            trigger = new[] { 13, 18, 21 }[number];
            events = new[] { 34, 41, 46 }[number];
            buffer = new long[Cc.Length];
            Registers = new SimoraSamRegs(Read, Write, 0, 4, 4, 1, 5, 1, 8, 4, 0xC, 4, 0x10, 4, 0x14, 4, 0x18, 4, 0x1E, 1, 0x20, 4, 0x24, 4, 0x28, 4, 0x2C, 4, 0x30, 4, 0x34, 4, 0x38, 2,
                0x3C, 4, 0x40, 4, 0x64, 2, 0x68, 4, 0x6C, 4).Many(0x44, 4, Cc.Length).Many(0x70, 4, Cc.Length);
            for(var i = 0; i < Cc.Length; i++)
            {
                var n = i;
                sys.Requests[trigger + 1 + n] = () => Capture(n) && Fresh[n];
                sys.Users[new[] { 6, 12, 16 }[number] + n] = up => { if(up && On && (evctrl >> 16 + n & 1) != 0) { sys.Sync(); Hold(); Catch(n); Flagged(); sys.Ask(); Next(); } };
            }
            for(var i = 0; i < 2; i++) { var n = i; sys.Users[new[] { 4, 10, 14 }[number] + n] = up => Event(n, up); }
        }

        public override void Reset()
        {
            Zero();
            ctrla = ctrlb = wexctrl = drvctrl = evctrl = inten = flags = status = patt = pattb = wave = waveb = valid = synced = 0;
            Array.Clear(buffer, 0, buffer.Length);
            period = periodb = Max << 0;
            asked = waits = false;
        }

        protected override bool On { get { return (ctrla & 2) != 0; } }
        protected override bool Standby { get { return (ctrla & 0x800) != 0; } }
        protected override int Prescaler { get { return SimoraSamTc.Divider(ctrla >> 8 & 7); } }
        protected override int Shape { get { return (int)(wave & 7); } }
        protected override long Top { get { return Shape == 1 ? Cc[0] : period >> Dither; } }
        protected override long Max { get { return number == 2 ? 0xFFFF : 0xFFFFFF; } }
        protected override bool Back { get { return (ctrlb & 1) != 0; } }
        protected override bool OneShot { get { return (ctrlb & 4) != 0; } }
        protected override bool Watched { get { return (inten & 0xF0007) != 0 || (evctrl & 0x0F000700) != 0; } }
        protected override bool ByEvents { get { return Act(0) == 2; } }
        protected override long Bottom { get { return 0; } }
        protected override bool Capture(int n) { return (ctrla >> 24 + n & 1) != 0; }

        protected override bool Output(int x)
        {
            if(!On) { return false; }
            if(!Running) { return (drvctrl >> x & 1) != 0 && (drvctrl >> 8 + x & 1) != 0; }
            var from = 0;
            switch(wexctrl & 3) { case 0: from = x % Cc.Length; break; case 1: from = x % (Cc.Length / 2); break; case 3: from = Math.Min(x, 1); break; }
            var level = Level(from) ^ (wave >> 16 + from & 1) != 0;
            if((patt >> x & 1) != 0) { level = (patt >> 8 + x & 1) != 0; }
            return level ^ (drvctrl >> 16 + x & 1) != 0;
        }

        private int Dither { get { var r = (int)(ctrla >> 5 & 3); return r == 0 ? 0 : 3 + r; } }
        private int Act(int n) { return (evctrl >> 14 + n & 1) != 0 ? (int)(evctrl >> 3 * n & 7) : 0; }

        protected override void Overflowed(bool update, bool flag)
        {
            if(update && (ctrlb & 2) == 0) { Buffers(); }
            if(!flag) { return; }
            flags |= 1;
            if((evctrl & 0x100) != 0) { sys.Happens(events); }
            sys.Strike(trigger);
        }

        private void Buffers()
        {
            if((valid & 1) != 0) { patt = pattb; }
            if((valid & 2) != 0) { wave = waveb; }
            if((valid & 4) != 0) { period = periodb; }
            for(var i = 0; i < Cc.Length; i++) { if((valid >> 8 + i & 1) != 0 && !Capture(i)) { Cc[i] = buffer[i] >> Dither; } }
            valid = 0;
        }

        protected override void Matched(int n)
        {
            flags |= 0x10000u << n;
            if((evctrl >> 24 + n & 1) != 0) { sys.Happens(events + 3 + n); }
            sys.Strike(trigger + 1 + n);
        }

        protected override void Flagged() { IRQ.Set((flags & inten) != 0); }

        private void Event(int n, bool up)
        {
            if((evctrl >> 14 + n & 1) == 0 || !On) { return; }
            if((evctrl >> 12 + n & 1) != 0) { up = !up; }
            sys.Sync();
            Hold();
            var act = Act(n);
            if(act == 1 && up) { Retrigger(); }
            else if(act == 7 && up) { status |= 0x4000u << n; flags |= 0x4000u << n; Halt(); }
            else if(n == 0)
            {
                if(act == 2 && up && Running) { Move(1); }
                else if(act == 3 && up) { Running = true; Show(); }
                else if(act == 4 && up) { Count = Count >= Top ? 0 : Count + 1; }
                else if(act == 5) { sys.Once(unit + ": counting while an event is active (EVACT0 COUNT) is not modelled"); }
            }
            else
            {
                if(act == 2) { ctrlb = up ? ctrlb | 1 : ctrlb & ~1u; }
                else if(act == 3 && up) { Halt(); }
                else if(act == 4 && up) { Count = Count == 0 ? Top : Count - 1; }
                else if(act == 5 || act == 6) { if(up) { Catch(act == 5 ? 0 : 1); Count = 0; } else { Catch(act == 5 ? 1 : 0); } }
            }
            Flagged();
            Show();
            sys.Ask();
            Next();
        }

        private void Retrigger()
        {
            if((status & 0xC000) != 0) { return; }
            Restart();
            flags |= 2;
            if((evctrl & 0x200) != 0) { sys.Happens(events + 1); }
        }

        private void Catch(int n)                             // CCx and CCBx are a queue of two
        {
            if(!Capture(n)) { return; }
            if(!Fresh[n]) { Cc[n] = Count; Fresh[n] = true; }
            else if((valid >> 8 + n & 1) == 0) { buffer[n] = Count; valid |= 0x100u << n; }
            else { flags |= 8; }
            flags |= 0x10000u << n;
            if((evctrl >> 24 + n & 1) != 0) { sys.Happens(events + 3 + n); }
        }

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'C', apb)) { return 0; }
            if(at >= 0x2C && at <= 0x34) { sys.Sync(); Again(); }
            switch(at)
            {
            case 0: return ctrla;
            case 4: case 5: return ctrlb;
            case 8: return waits && !Ready ? 0xFEu : 0;
            case 0x14: return wexctrl;
            case 0x18: return drvctrl;
            case 0x20: return evctrl;
            case 0x24: case 0x28: return inten;
            case 0x2C: return flags;
            case 0x30:
                var v = status | (Running ? 0u : 1u) | (valid & 7) << 5 | (valid >> 8) << 16;
                for(var i = 0; i < Cc.Length; i++) { if(Level(i)) { v |= 1u << 24 + i; } }
                return v;
            case 0x34:
                if(!asked && sys.Strict) { sys.Lacks(this, "text COUNT is read without a READSYNC command (CTRLBSET.CMD): it is an old value"); return synced; }
                asked = false;
                return sys.Strict ? synced : (uint)Count << Dither;
            case 0x38: return patt;
            case 0x3C: return wave;
            case 0x40: return (uint)period;
            case 0x64: return pattb;
            case 0x68: return waveb;
            case 0x6C: return (uint)periodb;
            }
            if(at >= 0x44 && at < 0x44 + 4 * Cc.Length)
            {
                var n = (at - 0x44) / 4;
                var got = (uint)Cc[n] << Dither;
                if(Fresh[n])
                {
                    Fresh[n] = (valid >> 8 + n & 1) != 0;
                    if(Fresh[n]) { Cc[n] = buffer[n]; valid &= ~(0x100u << n); } else { flags &= ~(0x10000u << n); Flagged(); }
                }
                return got;
            }
            return at >= 0x70 && at < 0x70 + 4 * Cc.Length ? (uint)buffer[(at - 0x70) / 4] : 0;
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'C', apb)) { return; }
            sys.Sync();
            Hold();
            switch(at)
            {
            case 0:
                if((value & 1) != 0) { Reset(); return; }
                var was = ctrla;
                ctrla = Merge(ctrla, value, On ? mask & 2 : mask) & 0x0F007F62;
                if((was & 2) == 0 && On) { Begin(Act(0) == 1 || Act(0) == 3 || Act(1) == 1); } else if((was & 2) != 0 && !On) { Running = false; Show(); }
                break;
            case 4: ctrlb &= ~(value & 7); break;
            case 5:
                ctrlb |= value & 7;
                switch(value >> 5 & 7)
                {
                case 1: Retrigger(); break;
                case 2: Halt(); break;
                case 3: Buffers(); break;
                case 4: synced = (uint)Count << Dither; asked = true; break;
                }
                if((value >> 3 & 3) != 0) { sys.Once(unit + ": the RAMP index commands are not modelled"); }
                break;
            case 0xC: case 0x10: if((value & 3) != 0) { sys.Once(unit + ": recoverable faults (FCTRLA, FCTRLB) are not modelled"); } break;
            case 0x14:
                wexctrl = Merge(wexctrl, value, mask);
                if((wexctrl & 0xF00) != 0) { sys.Once(unit + ": dead time (WEXCTRL.DTIEN) is not modelled"); }
                break;
            case 0x18: drvctrl = Merge(drvctrl, value, mask); break;
            case 0x20: evctrl = Merge(evctrl, value, mask); break;
            case 0x24: inten &= ~value; break;
            case 0x28: inten |= value & 0x000FF80F; break;
            case 0x2C: flags &= ~value; break;
            case 0x30: status &= ~(value & 0xC000); if((value & 1) != 0 && On && (status & 0xC000) == 0) { Running = true; } break;
            case 0x34: Count = (Merge((uint)Count << Dither, value, mask) >> Dither) & Max; break;
            case 0x38: patt = Merge(patt, value, mask); break;
            case 0x3C: wave = Merge(wave, value, mask); Said(wave); break;
            case 0x40: period = Merge((uint)period, value, mask) & Max; Said(0); break;
            case 0x64: pattb = Merge(pattb, value, mask); valid |= 1; break;
            case 0x68: waveb = Merge(waveb, value, mask); valid |= 2; Said(waveb); break;
            case 0x6C: periodb = Merge((uint)periodb, value, mask) & Max; valid |= 4; break;
            default:
                if(at >= 0x70) { var b = (at - 0x70) / 4; buffer[b] = Merge((uint)buffer[b], value, mask) & Max; valid |= 0x100u << b; }
                else if(at >= 0x44) { var c = (at - 0x44) / 4; Cc[c] = (Merge((uint)Cc[c] << Dither, value, mask) & Max) >> Dither; }
                break;
            }
            waits = true;
            Flagged();
            Show();
            Next();
        }

        private void Said(uint w)
        {
            if((w & 0x30) != 0) { sys.Once(unit + ": RAMP2 (WAVE.RAMP) is not modelled"); }
            if((w & 0x0F000F80) != 0) { sys.Once(unit + ": circular buffers and swap (WAVE) are not modelled"); }
            if(Dither > 0) { sys.Once(unit + ": dithering (CTRLA.RESOLUTION) is not modelled: the cycles are all alike"); }
        }

        private readonly int number, events;
        private readonly long[] buffer;
        private uint ctrla, ctrlb, wexctrl, drvctrl, evctrl, inten, flags, status, patt, pattb, wave, waveb, valid, synced;
        private long period, periodb;
        private bool asked, waits;
    }
}
