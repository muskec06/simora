// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: which functions and lines of the firmware ran (simora/coverage.py). renode.py loads this file and
//   functions: Miscellaneous.SimoraFunctions @ sysbus 0xDFF30000
// `sysbus.functions Watch "8001234,8001300"` waits for these addresses (hex), `sysbus.functions Read` answers those that ran. A hook that fired once
// is taken away again, so the run is as fast as without; the block hook of the engine (every block, every time) made it 1.75 times slower.
using System;
using System.Collections.Generic;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraFunctions : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraFunctions(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 4;

        public void Reset()   // the chip's reset; what ran stays
        {
        }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        public void Watch(string addresses)
        {
            var cpu = machine.SystemBus.GetCPUs().OfType<TranslationCPU>().First();
            foreach(var a in addresses.Split(','))
            {
                var at = Convert.ToUInt64(a, 16);
                cpu.RemoveHooksAt(at);   // out of a snapshot it comes back switched off, and a second one beside it stays off too
                cpu.AddHook(at, (c, pc) =>
                {
                    if(seen.Add(pc))
                    {
                        c.RemoveHooksAt(pc);
                    }
                });
            }
        }

        public string Read() => "ran " + string.Join(",", seen.Select(a => a.ToString("x"))) + " end";

        private readonly HashSet<ulong> seen = new HashSet<ulong>();
        private readonly IMachine machine;
    }
}
