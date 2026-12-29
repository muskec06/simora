// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: square waves of a scenario on GPIO inputs (`drive: {PB5: {hz: 440, duty: 0.3, pulses: 100}}`). Output i goes to the i-th pin the runner listed:
//   tzwaves: Miscellaneous.SimoraWaves @ sysbus 0xDFEF0000
//       0 -> gpioPortB@5
// Every edge is counted from the wave's start in nanoseconds of virtual time, so a period that is no whole number of them does not drift.
using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraWaves : IDoubleWordPeripheral, IKnownSize, INumberedGPIOOutput
    {
        public SimoraWaves(IMachine machine, int outputs)
        {
            waves = Enumerable.Range(0, outputs).Select(i => new Wave()).ToArray();
            foreach(var w in waves)
            {
                var wave = w;
                w.Timer = new LimitTimer(machine.ClockSource, 1000000000, this, "simora-wave", 1, Direction.Ascending, false, WorkMode.OneShot, true, false, 1);
                w.Timer.LimitReached += () => Edge(wave);
            }
            Connections = new ReadOnlyDictionary<int, IGPIO>(Enumerable.Range(0, outputs).ToDictionary(i => i, i => (IGPIO)waves[i].Pin));
        }

        public long Size { get { return 0x100; } }
        public IReadOnlyDictionary<int, IGPIO> Connections { get; private set; }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Reset() { }                    // the world outside the chip goes on

        public void Level(int i, bool high)        // a steady level ends the wave
        {
            waves[i].Timer.Enabled = false;
            waves[i].Pin.Set(high);
        }

        public void Begin(int i, double hz, double duty, long pulses)      // high first; pulses 0: without end, else it rests low
        {
            var w = waves[i];
            w.Period = 1e9 / hz;
            w.High = duty * w.Period;
            w.Left = pulses;
            w.At = w.Count = 0;
            w.Pin.Set(true);
            Arm(w);
        }

        private void Edge(Wave w)
        {
            w.At = w.Next;
            if(w.Pin.IsSet)
            {
                w.Pin.Set(false);
                w.Count++;
                if(w.Left > 0 && w.Count >= w.Left) { w.Timer.Enabled = false; return; }
            }
            else { w.Pin.Set(true); }
            Arm(w);
        }

        private void Arm(Wave w)
        {
            w.Next = (long)Math.Round(w.Count * w.Period + (w.Pin.IsSet ? w.High : 0));
            w.Timer.Enabled = false;
            w.Timer.Limit = (ulong)Math.Max(1, w.Next - w.At);
            w.Timer.Value = 0;
            w.Timer.Enabled = true;
        }

        private class Wave
        {
            public readonly GPIO Pin = new GPIO();
            public LimitTimer Timer;
            public double Period, High;
            public long At, Next, Count, Left;
        }

        private readonly Wave[] waves;
    }
}
