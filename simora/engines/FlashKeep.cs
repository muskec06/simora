// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a flash region to a file and back, for a power cut (scenario step `power: cycle`): the machine that starts
// next gets the flash as the last one left it. renode.py loads this file with `include @FlashKeep.cs`.
// `At n` and `Region path address size`: a power cut right at the end of the n-th erase from now (simora stress). An erase takes no time here,
// so the CPU would have written the page again long before anybody could stop it: the regions are saved at the erase itself. The flash
// units (Stm32Flash, NrfPower, ImxrtFlexSpi, FlashTell) tell an erase with two writes, size to 0x0 and address to 0x4.
using System;
using System.Collections.Generic;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraFlashKeep : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraFlashKeep(IMachine machine)
        {
            bus = machine.GetSystemBus(this);
        }

        public long Size => 0x10;

        public void Save(string path, ulong address, int size)
        {
            File.WriteAllBytes(path, bus.ReadBytes(address, size));
        }

        public void Load(string path, ulong address)
        {
            bus.WriteBytes(File.ReadAllBytes(path), address);
        }

        public void At(int erases)
        {
            left = erases;
            regions.Clear();
        }

        public void Region(string path, ulong address, int size)
        {
            regions.Add(Tuple.Create(path, address, size));
        }

        public void Reset() { }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0)
            {
                erased = value;
            }
            else if(offset == 4 && left > 0 && --left == 0)
            {
                foreach(var r in regions)
                {
                    var data = bus.ReadBytes(r.Item2, r.Item3);
                    for(ulong a = Math.Max(value, r.Item2); a < Math.Min((ulong)value + erased, r.Item2 + (ulong)r.Item3); a++)
                    {
                        data[a - r.Item2] = 0xFF;   // FlashTell speaks before Renode's unit erases
                    }
                    File.WriteAllBytes(r.Item1, data);
                }
            }
        }

        private readonly List<Tuple<string, ulong, int>> regions = new List<Tuple<string, ulong, int>>();
        private int left;
        private uint erased;
        private readonly IBusController bus;
    }
}
