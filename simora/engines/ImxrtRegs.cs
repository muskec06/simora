// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT1064 registers that only have to keep what the firmware writes. Renode answers IOMUXC reads with a value that
// flips at every read, and the CCM clock gates are plain tags. ChipSetup.cs reads both to tell whether a bus has its
// pads and its clock. Loaded with `include @ImxrtRegs.cs`:
//   iomuxc: Miscellaneous.SimoraImxrtRegs @ sysbus <0x401F8000, +0x4000>
//       size: 0x4000; resetValue: 0
//   ccgr: Miscellaneous.SimoraImxrtRegs @ sysbus <0x400FC068, +0x20>
//       size: 0x20; resetValue: 0xFFFFFFFF
// The clock gates are all open after a reset. The pads' own reset values are not modelled (they read 0, and most are in
// GPIO mode, ALT5, on the chip): no bus signal is routed at reset either way as far as NXP's pin data tells.
using System.Linq;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraImxrtRegs : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtRegs(int size, uint resetValue)
        {
            this.resetValue = resetValue;
            values = Enumerable.Repeat(resetValue, size / 4).ToArray();
        }

        public long Size => values.Length * 4;

        public uint ReadDoubleWord(long offset) => values[offset / 4];

        public void WriteDoubleWord(long offset, uint value)
        {
            values[offset / 4] = value;
        }

        public void Reset()
        {
            for(var i = 0; i < values.Length; i++)
            {
                values[i] = resetValue;
            }
        }

        private readonly uint resetValue;
        private readonly uint[] values;
    }
}
