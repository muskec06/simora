// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT FlexPWM for Renode 1.17, whose IMXRT_PWM is a register stub without counters or outputs.
// The engine removes the stub and loads, for PWM1..4,
//   pwm1: Timers.SimoraImxrtFlexPwm @ sysbus 0x403DC000
//       A0 -> tzgpio@3
// A<n> and B<n> are the PWM_A and PWM_B outputs of submodule n; the engine connects those of the pins a scenario
// watches (the pad to submodule table is in simora/engines/renode.py, from the Teensy 4 core).
// Modelled: the 16-bit register file of four submodules plus OUTEN, MASK, SWCOUT, DTSRCSEL, MCTRL (RUN, LDOK
// accepted and ignored: values act at once), MCTRL2; per submodule INIT, CTRL (PRSC, bits 6:4), VAL1 (period end),
// VAL2/VAL3 (A) and VAL4/VAL5 (B). Edge-aligned output: A and B go high at the start of every period and low after
// (VAL3 - VAL2) and (VAL5 - VAL4) counts; the rising edge is not moved by VAL2 or VAL4 (the phase does not change
// the duty or the frequency). Period = VAL1 - INIT + 1 counts of busHz / 2^PRSC. An output is driven only while
// its OUTEN bit and the submodule's RUN bit are set; otherwise low.
// Not modelled: the X channel, center alignment and dead time, fractional values, fault inputs, capture, input
// triggers, interrupts and DMA, MASK and SWCOUT, force, load okay timing.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraImxrtFlexPwm : IWordPeripheral, IKnownSize
    {
        public SimoraImxrtFlexPwm(IMachine machine, ulong busHz = 150000000)
        {
            this.machine = machine;
            this.busHz = busHz;
            A0 = new GPIO(); A1 = new GPIO(); A2 = new GPIO(); A3 = new GPIO();
            B0 = new GPIO(); B1 = new GPIO(); B2 = new GPIO(); B3 = new GPIO();
            outs = new[] { new[] { A0, B0 }, new[] { A1, B1 }, new[] { A2, B2 }, new[] { A3, B3 } };
            for(var s = 0; s < 4; s++)
            {
                var sm = s;
                period[s] = new LimitTimer(machine.ClockSource, busHz, this, "pwm-period" + s, 2, Direction.Descending,
                                           false, WorkMode.Periodic, true, false, 1);
                period[s].LimitReached += () => PeriodStart(sm);
                for(var c = 0; c < 2; c++)
                {
                    var ch = c;
                    fall[s, c] = new LimitTimer(machine.ClockSource, busHz, this, "pwm-fall" + s + c, 2, Direction.Descending,
                                                false, WorkMode.OneShot, true, false, 1);
                    fall[s, c].LimitReached += () => outs[sm][ch].Set(false);
                }
            }
        }

        public long Size { get { return 0x1000; } }
        public GPIO A0 { get; private set; }
        public GPIO A1 { get; private set; }
        public GPIO A2 { get; private set; }
        public GPIO A3 { get; private set; }
        public GPIO B0 { get; private set; }
        public GPIO B1 { get; private set; }
        public GPIO B2 { get; private set; }
        public GPIO B3 { get; private set; }

        public ushort ReadWord(long offset)
        {
            var i = (int)(offset >> 1);
            if(i < 0 || i >= regs.Length)
            {
                return 0;
            }
            return regs[i];
        }

        public void WriteWord(long offset, ushort value)
        {
            var i = (int)(offset >> 1);
            if(i < 0 || i >= regs.Length)
            {
                return;
            }
            if(offset == 0x188)                    // MCTRL: LDOK (3:0) and CLDOK (7:4) have no stored state
            {
                regs[i] = (ushort)(value & 0xFF00);
            }
            else
            {
                regs[i] = value;
            }
            for(var s = 0; s < 4; s++)
            {
                Apply(s);
            }
        }

        public void Reset()
        {
            Array.Clear(regs, 0, regs.Length);
            for(var s = 0; s < 4; s++)
            {
                Apply(s);
            }
        }

        private ushort Sm(int s, int off)
        {
            return regs[(s * 0x60 + off) >> 1];
        }

        private void Apply(int s)
        {
            var run = (regs[0x188 >> 1] & (0x100 << s)) != 0;
            var init = (int)Sm(s, 0x02);
            var val1 = (int)Sm(s, 0x0E);
            var counts = val1 - init + 1;
            if(!run || counts < 2)
            {
                period[s].Enabled = false;
                for(var c = 0; c < 2; c++)
                {
                    fall[s, c].Enabled = false;
                    outs[s][c].Set(false);
                }
                started[s] = false;
                return;
            }
            var freq = busHz >> ((Sm(s, 0x06) >> 4) & 7);
            if(freq < 1UL)
            {
                freq = 1UL;
            }
            if(started[s] && period[s].Frequency == freq && (long)period[s].Limit == counts)
            {
                return;                             // only duty registers changed: they act at the next period
            }
            period[s].Enabled = false;
            period[s].Frequency = freq;
            period[s].Limit = (ulong)counts;
            period[s].ResetValue();
            period[s].Enabled = true;
            started[s] = true;
            PeriodStart(s);
        }

        private void PeriodStart(int s)
        {
            var counts = (int)Sm(s, 0x0E) - (int)Sm(s, 0x02) + 1;
            var outen = regs[0x180 >> 1];
            for(var c = 0; c < 2; c++)
            {
                var enabled = (outen & (c == 0 ? 0x800 >> (3 - s) : 0x80 >> (3 - s))) != 0;
                var high = (int)Sm(s, c == 0 ? 0x16 : 0x1E) - (int)Sm(s, c == 0 ? 0x12 : 0x1A);
                fall[s, c].Enabled = false;
                fall[s, c].Frequency = period[s].Frequency;
                if(!enabled || high <= 0)
                {
                    outs[s][c].Set(false);
                }
                else if(high >= counts)
                {
                    outs[s][c].Set(true);
                }
                else
                {
                    outs[s][c].Set(true);
                    fall[s, c].Limit = (ulong)high;
                    fall[s, c].ResetValue();
                    fall[s, c].Enabled = true;
                }
            }
        }

        private readonly IMachine machine;
        private readonly ulong busHz;
        private readonly ushort[] regs = new ushort[0x200];
        private readonly GPIO[][] outs;
        private readonly LimitTimer[] period = new LimitTimer[4];
        private readonly LimitTimer[,] fall = new LimitTimer[4, 2];
        private readonly bool[] started = new bool[4];
    }
}
