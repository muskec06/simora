// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT Periodic Interrupt Timer (PIT), for Renode (Verino's vr::AnalogStream on the MIMXRT1064 takes one
// sample per PIT interrupt). Renode's platform has the PIT only as an address tag. renode.py loads this file with
// `include @ImxrtPit.cs` and adds
//   pit: Timers.SimoraImxrtPit @ sysbus 0x40084000
//       frequency: 24000000
//       IRQ -> nvic@122
// Registers (NXP MIMXRT1064.h, PIT_Type): MCR 0x0 (MDIS bit 1 stops all channels, FRZ bit 0), LTMR64H/L 0xE0/0xE4
// (lifetime timer: reads 0, not modelled), channel n at 0x100 + 0x10 n: LDVAL (counts - 1), CVAL (the counter),
// TCTRL (TEN bit 0, TIE bit 1, CHN bit 2), TFLG (TIF bit 0, write 1 to clear). Each enabled channel counts down
// from LDVAL at `frequency` (the PERCLK the firmware assumes: Verino's VR_MCUX_PIT_HZ), or at PERCLK once the firmware has set it (ImxrtRegs.cs), and sets TIF when it wraps;
// all four channels share one interrupt line, raised while any channel has TIF and TIE.
// Not modelled: chained channels (CHN), the lifetime timer, a new LDVAL waiting for the next reload (here it takes
// effect at once), FRZ in debug halt.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraImxrtPit : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtPit(IMachine machine, ulong frequency = 24000000)
        {
            IRQ = new GPIO();
            for(var c = 0; c < Channels; c++)
            {
                var ch = c;
                timers[c] = new LimitTimer(machine.ClockSource, frequency, this, "simora-pit" + c, 0xFFFFFFFF,
                                           Direction.Descending, false, WorkMode.Periodic, true, false, 1);
                timers[c].LimitReached += () =>
                {
                    tflg[ch] = true;
                    UpdateIrq();
                };
            }
            Reset();
        }

        public GPIO IRQ { get; }

        public void Clock(ulong hz)   // PERCLK as the firmware set it (ImxrtRegs.cs)
        {
            foreach(var timer in timers)
            {
                timer.Frequency = hz;
            }
        }

        public long Size => 0x4000;

        public void Reset()
        {
            mcr = 0x2;   // MDIS: the module is off after reset
            for(var c = 0; c < Channels; c++)
            {
                timers[c].Enabled = false;
                ldval[c] = 0;
                tctrl[c] = 0;
                tflg[c] = false;
            }
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0x0)
            {
                return mcr;
            }
            if(offset < 0x100 || offset >= 0x100 + 0x10 * Channels)
            {
                return 0;   // LTMR64H/L and reserved space
            }
            var c = (int)((offset - 0x100) / 0x10);
            switch(offset & 0xF)
            {
                case 0x0: return ldval[c];
                case 0x4: return timers[c].Enabled ? (uint)timers[c].Value : ldval[c];
                case 0x8: return tctrl[c];
                case 0xC: return tflg[c] ? 1u : 0u;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x0)
            {
                mcr = value & 0x3;
                for(var c = 0; c < Channels; c++)
                {
                    Run(c);
                }
                return;
            }
            if(offset < 0x100 || offset >= 0x100 + 0x10 * Channels)
            {
                return;
            }
            var ch = (int)((offset - 0x100) / 0x10);
            switch(offset & 0xF)
            {
                case 0x0:
                    ldval[ch] = value;
                    timers[ch].Limit = (ulong)value + 1;   // LDVAL + 1 counts a period
                    break;
                case 0x8:
                    var wasOn = (tctrl[ch] & Ten) != 0;
                    tctrl[ch] = value & 0x7;
                    if((value & 0x4) != 0)
                    {
                        this.Log(LogLevel.Warning, "PIT channel {0}: chained mode (CHN) is not modelled", ch);
                    }
                    if(!wasOn && (value & Ten) != 0)
                    {
                        timers[ch].ResetValue();   // TEN 0 -> 1 loads LDVAL
                    }
                    Run(ch);
                    UpdateIrq();
                    break;
                case 0xC:
                    if((value & 1) != 0)
                    {
                        tflg[ch] = false;
                        UpdateIrq();
                    }
                    break;
            }
        }

        private void Run(int c)
        {
            timers[c].Enabled = (mcr & 0x2) == 0 && (tctrl[c] & Ten) != 0;
        }

        private void UpdateIrq()
        {
            var on = false;
            for(var c = 0; c < Channels; c++)
            {
                on |= tflg[c] && (tctrl[c] & Tie) != 0;
            }
            IRQ.Set(on);
        }

        private const int Channels = 4;
        private const uint Ten = 0x1;
        private const uint Tie = 0x2;
        private readonly LimitTimer[] timers = new LimitTimer[Channels];
        private readonly uint[] ldval = new uint[Channels];
        private readonly uint[] tctrl = new uint[Channels];
        private readonly bool[] tflg = new bool[Channels];
        private uint mcr;
    }
}
