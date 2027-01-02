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
//   ccmAnalog: Miscellaneous.SimoraImxrtAnalog @ sysbus 0x400D8000
// The PLLs (CCM_ANALOG), each with its set, clear and toggle address: NXP's SDK waits for LOCK, and works the UARTs' clock out from PLL_USB1. A powered PLL is locked at
// once. After the boot ROM PLL_USB1 runs at 480 MHz (Zephyr relies on it) and PLL_SYS at 528 MHz, as Renode's tag had it; the others read 0. (Renode's stand-in gives another value at every read: Zephyr's UART clock was 0 Hz by it.) The crystal is steady. Nothing else follows these registers.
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

    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraImxrtAnalog : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtAnalog()
        {
            Reset();
        }

        public long Size => 0x4000;

        public void Reset()
        {
            System.Array.Clear(values, 0, values.Length);
            values[0x10 / 16] = 0x3000;      // PLL_USB1: POWER, ENABLE
            values[0x30 / 16] = 0x2001;      // PLL_SYS: ENABLE, 24 MHz x 22
        }

        public uint ReadDoubleWord(long offset)
        {
            var n = offset / 16;
            if(n >= values.Length) { return 0; }
            var value = values[n];
            switch(n * 16)
            {
            case 0x10: case 0x20: return value | ((value & 0x1000) != 0 ? Lock : 0);          // POWER
            case 0x00: case 0x30: case 0x70: case 0xA0: case 0xE0: return value | ((value & 0x1000) == 0 ? Lock : 0);   // POWERDOWN
            case 0x150: return value | 0x8000;                                                // OSC_XTALOK
            case 0x270: return value | 0x10000;                                               // XTALOSC_PWRUP_STAT
            default: return value;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var n = offset / 16;
            if(n >= values.Length) { return; }
            switch(offset & 0xC)
            {
            case 0x0: values[n] = value; break;
            case 0x4: values[n] |= value; break;
            case 0x8: values[n] &= ~value; break;
            default: values[n] ^= value; break;
            }
            values[n] &= ~(n * 16 < 0xF0 ? Lock : 0);
        }

        private const uint Lock = 1u << 31;
        private readonly uint[] values = new uint[0x28];
    }
}
