// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: RAM as a chip has it after power-up, with content that means nothing instead of zeros. renode.py calls it once, before
// the firmware is loaded:
//   ramFill: Miscellaneous.SimoraRamFill @ sysbus 0xDFF70000
//   sysbus.ramFill Fill 1
// The content is the same for the same seed, so a run can be repeated. Every memory of the machine in the RAM ranges of Cortex-M
// (0x20000000 to 0x3FFFFFFF) and the STM32's core-coupled RAM at 0x10000000 is filled.
using System;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Memory;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraRamFill : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraRamFill(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 0x10;

        public void Fill(uint seed)
        {
            this.seed = seed;
            foreach(var memory in machine.GetPeripheralsOfType<MappedMemory>())
            {
                var at = machine.SystemBus.GetRegistrationPoints(memory).Select(p => p.Range.StartAddress)
                    .FirstOrDefault(a => (a >= 0x20000000 && a < 0x40000000) || a == 0x10000000);
                if(at == 0)
                {
                    continue;
                }
                var data = new byte[memory.Size];
                var x = (seed ^ (uint)(at >> 8)) | 1;
                for(var i = 0; i < data.Length; i++)     // xorshift32
                {
                    x ^= x << 13;
                    x ^= x >> 17;
                    x ^= x << 5;
                    data[i] = (byte)(x >> 24);
                }
                memory.WriteBytes(0, data, 0, data.Length);
                this.Log(LogLevel.Info, "RAM at 0x{0:X8}: {1} bytes filled, seed {2}", at, data.Length, seed);
            }
        }

        // The lowest address in [from, to) that no longer holds what Fill wrote there, or zero in a machine that was not filled; `to`: none.
        public string Lowest(uint from, uint to)
        {
            foreach(var memory in machine.GetPeripheralsOfType<MappedMemory>())
            {
                var at = machine.SystemBus.GetRegistrationPoints(memory).Select(p => p.Range.StartAddress)
                    .FirstOrDefault(a => a <= from && to <= a + (ulong)memory.Size);
                if(at == 0)
                {
                    continue;
                }
                var data = memory.ReadBytes(0, (int)(to - at));
                var x = (seed ^ (uint)(at >> 8)) | 1;
                for(var i = 0; i < data.Length; i++)
                {
                    x ^= x << 13;
                    x ^= x >> 17;
                    x ^= x << 5;
                    if(i >= (int)(from - at) && data[i] != (seed == 0 ? 0 : (byte)(x >> 24)))
                    {
                        return "lowest " + (at + (ulong)i);
                    }
                }
                return "lowest " + to;
            }
            return "no memory there";
        }

        public string Read(uint from, int count) => "bytes " + BitConverter.ToString(machine.SystemBus.ReadBytes(from, count, onlyMemory: true)).Replace("-", "");

        public void Reset() { }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value) { }

        private uint seed;
        private readonly IMachine machine;
    }
}
