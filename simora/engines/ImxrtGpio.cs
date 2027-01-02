// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT GPIO with its two interrupt outputs, for Renode. The chip has one interrupt for pins 0..15 and one for 16..31 of each
// GPIO (RT1064 reference manual, interrupt sources: GPIOx_Combined_0_15 and _16_31). Renode's IMXRT_GPIO has a single output; wired to
// both, a pin of one half also raised the other half's interrupt, whose handler finds nothing to clear, and the firmware never got out of it.
// And a write to DR_SET, DR_CLEAR or DR_TOGGLE changed every pin of the port, so two outputs of one port could not differ.
// Everything else is Renode's model. renode.py puts this class in its place in the platform and wires
//   LowIRQ -> nvic@80 + 2 * (n - 1), HighIRQ -> nvic@81 + 2 * (n - 1)     (GPIO1..5)
using System.Collections.Generic;
using System.Linq;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.GPIOPort
{
    public class SimoraImxrtGpio : IMXRT_GPIO, IDoubleWordPeripheral, INumberedGPIOOutput
    {
        public SimoraImxrtGpio(IMachine machine) : base(machine)
        {
            LowIRQ = new GPIO();
            HighIRQ = new GPIO();
            Connections = Enumerable.Range(0, 32).ToDictionary(i => i, i => (IGPIO)new GPIO());
        }

        // What the pins do outside: an output its DR bit, an input low, but high once it has been an output. That is how open-drain lines
        // are driven on this chip (DR 0, direction switched), and such a line has a pull-up; the stock model shows it low all the time.
        public new IReadOnlyDictionary<int, IGPIO> Connections { get; }

        public new uint ReadDoubleWord(long offset) => base.ReadDoubleWord(offset);

        public new void WriteDoubleWord(long offset, uint value)
        {
            // DR_SET, DR_CLEAR and DR_TOGGLE act on the bits written as 1; the stock model does it to all 32 pins.
            if(offset == Dr || offset == DrSet || offset == DrClear || offset == DrToggle)
            {
                data = offset == DrSet ? data | value : offset == DrClear ? data & ~value : offset == DrToggle ? data ^ value : value;
                base.WriteDoubleWord(Dr, data);
            }
            else
            {
                base.WriteDoubleWord(offset, value);
                if(offset == Gdir)
                {
                    released = (released | direction) & ~value;
                    direction = value;
                    directed?.Invoke(value);
                }
            }
            var levels = (direction & data) | released;
            for(var i = 0; i < 32; i++)
            {
                Connections[i].Set((levels >> i & 1) != 0);
            }
            Split();
        }

        public override void OnGPIO(int number, bool value)
        {
            base.OnGPIO(number, value);
            Split();
        }

        public override void Reset()
        {
            base.Reset();
            data = direction = released = 0;
            foreach(var c in Connections.Values)
            {
                c.Unset();
            }
            LowIRQ.Unset();
            HighIRQ.Unset();
        }

        public GPIO LowIRQ { get; }

        public GPIO HighIRQ { get; }

        private void Split()
        {
            var pending = base.ReadDoubleWord(Isr) & base.ReadDoubleWord(Imr);
            LowIRQ.Set((pending & 0xFFFF) != 0);
            HighIRQ.Set((pending >> 16) != 0);
        }

        public System.Action<uint> Directed { set { directed = value; } }     // Pulls.cs, after a write of GDIR

        [Transient]
        private System.Action<uint> directed;

        private uint data, direction, released;
        private const long Dr = 0x00, Gdir = 0x04, DrSet = 0x84, DrClear = 0x88, DrToggle = 0x8C;
        private const long Imr = 0x14;
        private const long Isr = 0x18;
    }
}
