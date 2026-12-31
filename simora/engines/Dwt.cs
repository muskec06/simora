// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the cycle counter of the Cortex-M3, M4, M7 and M33 debug unit (DWT->CYCCNT). Renode's platforms of these chips have none, so a read
// gave 0 for ever: Arduino's delayMicroseconds() and every driver that waits on the counter hung.
//   dwt: Miscellaneous.SimoraDwt @ sysbus 0xE0001000
//   sysbus.dwt Attach      (the core's clock from the SysTick; ClockTree.cs follows the firmware's changes)
// Source: Armv7-M ARM (DDI 0403) C1.8. The count follows virtual time at the core's clock, not the instructions run, and stands while CYCCNTENA
// is 0. Not modelled: DEMCR.TRCENA (a firmware that forgets it counts here, not on a chip), the comparators, the other counters, the M7's lock.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraDwt : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraDwt(IMachine machine)
        {
            this.machine = machine;
            counter = new LimitTimer(machine.ClockSource, 1000000, this, "cyccnt", uint.MaxValue, Direction.Ascending, false, WorkMode.Periodic);
        }

        public void Attach()
        {
            machine.TryGetByName("sysbus.nvic", out IPeripheral nvic);
            Clock(Convert.ToUInt64(nvic.GetType().GetProperty("Frequency").GetValue(nvic)));
        }

        public void Clock(ulong hz)
        {
            fresh = false;
            counter.Frequency = frequency = Math.Max(1, hz);
        }

        public long Size => 0x1000;

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x0:
                return 0x40000000u | (counter.Enabled ? 1u : 0u);   // four comparators
            case 0x4:
                return Count();
            }
            return 0;
        }

        // Bringing Renode's clock up to date costs 3 us of real time, and delayMicroseconds() reads the counter in a loop: 100 us of virtual time took 6 ms.
        // So it is done every 5 us of instructions and at the first read in a slice; in between the instructions run since then tell the cycles.
        private uint Count()
        {
            if(!machine.SystemBus.TryGetCurrentCPU(out var current) || !(current is TranslationCPU cpu))
            {
                return (uint)counter.Value;
            }
            var ran = cpu.ExecutedInstructions - from;           // below from it wraps to a large number
            if(!fresh || ran >= 5 * cpu.PerformanceInMips || machine.ElapsedVirtualTime.TimeElapsed != at)
            {
                cpu.SyncTime();
                seen = counter.Value;
                at = machine.ElapsedVirtualTime.TimeElapsed;
                from = cpu.ExecutedInstructions;
                fresh = counter.Enabled;
                ran = 0;
            }
            return (uint)(seen + ran * frequency / (cpu.PerformanceInMips * 1000000UL));
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            fresh = false;
            if(offset == 0x0)
            {
                counter.Enabled = (value & 1) != 0;
            }
            else if(offset == 0x4)
            {
                counter.Value = value;
            }
        }

        public void Reset()
        {
            fresh = false;
            counter.Reset();
            counter.Frequency = frequency;   // LimitTimer.Reset puts the first one back
        }

        private ulong frequency = 1000000, seen, from;
        private TimeInterval at;
        private bool fresh;
        private readonly LimitTimer counter;
        private readonly IMachine machine;
    }
}
