// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: did the firmware set the chip up for a bus? The bridges (SocketI2C.cs, SocketSPI.cs) ask before a transfer; a bus
// without its pins or its clock reaches no device, as on the chip. Renode's bus units work whatever the pins and the
// clock enable bits say. Loaded with `include @ChipSetup.cs` and
//   chipSetup: Miscellaneous.SimoraChipSetup @ sysbus 0xDFFD0000     (an address no firmware uses)
// Each included .cs is its own assembly, so the bridges call Missing() by reflection. The needs come from simora/stm32gen.py (bus_needs), one text per bus:
//   needs = need;need...   need = label:alternative|alternative...   alternative = check&check...
//   check = address,mask,value (hex): the 32-bit register & mask equals the value; "!value": it differs from it
using System;
using System.Globalization;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraChipSetup : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraChipSetup(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 4;

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        public void Reset()
        {
        }

        // The labels of the needs that are not met, with a space between; "" when the bus is ready.
        public string Missing(string needs)
        {
            return string.Join(" ", needs.Split(';').Where(n => n.Length > 0)
                .Where(n => !n.Substring(n.IndexOf(':') + 1).Split('|').Any(a => a.Split('&').All(c => Holds(c))))
                .Select(n => n.Substring(0, n.IndexOf(':'))));
        }

        private bool Holds(string check)
        {
            var t = check.Split(',');
            var not = t[2][0] == '!';
            var value = machine.SystemBus.ReadDoubleWord(Hex(t[0])) & (uint)Hex(t[1]);
            return (value == (uint)Hex(not ? t[2].Substring(1) : t[2])) != not;
        }

        private static ulong Hex(string s) => ulong.Parse(s, NumberStyles.HexNumber, CultureInfo.InvariantCulture);

        private readonly IMachine machine;
    }
}
