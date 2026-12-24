// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a flash region to a file and back, for a power cut (scenario step `power: cycle`): the machine that starts
// next gets the flash as the last one left it. renode.py loads this file with `include @FlashKeep.cs`.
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

        public void Reset() { }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value) { }

        private readonly IBusController bus;
    }
}
