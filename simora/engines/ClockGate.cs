// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32 units whose clock enable bit is clear do not answer. On the chip a write to such a unit is lost and a read gives
// 0 (e.g. RM0383 6.3); Renode's units answer always. This model watches the RCC's enable registers and locks the units
// on the bus (Renode's SetPeripheralEnabled: reads 0, writes ignored, a warning in the log that names the unit).
//   clockGate: Miscellaneous.SimoraClockGate @ sysbus 0xDFFB0000 { units: "30,0,gpioPortA 30,1,gpioPortB ..." }
//   sysbus.clockGate Attach
// units: RCC register offset (hex), bit, peripheral name (from simora/stm32gen.py, clock_gates). After a reset every unit listed is
// off. Not modelled: a unit that is running keeps running when its clock goes off (a timer counts on); 8 and 16 bit writes
// to the enable registers are taken as the bits they write.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraClockGate : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraClockGate(IMachine machine, string units)
        {
            this.machine = machine;
            this.units = units;
        }

        public long Size => 4;

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        // Once, after the platform is complete.
        public void Attach()
        {
            foreach(var unit in units.Split(' '))
            {
                var t = unit.Split(',');
                if(!machine.TryGetByName("sysbus." + t[2], out IPeripheral peripheral))
                {
                    this.Log(LogLevel.Error, "no unit {0} in this platform", t[2]);
                    continue;
                }
                var offset = long.Parse(t[0], NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                gates.Add(new Gate { Offset = offset, Mask = 1u << int.Parse(t[1], CultureInfo.InvariantCulture), Unit = peripheral });
            }
            Watch();
            Reset();
        }

        // After Attach, and again after a snapshot was loaded: hooks are not in it.
        public void Watch()
        {
            machine.TryGetByName("sysbus.rcc", out IBusPeripheral rcc);
            // Renode keeps one write hook per unit, the last one set: the models that watched the RCC before hear of a write from here.
            var others = new[] { "iwdg", "clockTree" }
                .Select(n => machine.TryGetByName("sysbus." + n, out IPeripheral p) ? p : null).Where(p => p != null)
                .Select(p => (Action<long, uint, uint>)Delegate.CreateDelegate(typeof(Action<long, uint, uint>), p, "RccWrite")).ToArray();
            Action<long, uint, uint> written = (off, v, lanes) =>
            {
                RccWrite(off, v, lanes);
                foreach(var other in others)
                {
                    other(off, v, lanes);
                }
            };
            machine.SystemBus.SetHookBeforePeripheralWrite<uint>(rcc, (v, off) => { written(off, v, 0xFFFFFFFF); return v; });
            machine.SystemBus.SetHookBeforePeripheralWrite<ushort>(rcc, (v, off) =>
                { written(off & ~3L, (uint)v << (int)(8 * (off & 3)), 0xFFFFu << (int)(8 * (off & 3))); return v; });
            machine.SystemBus.SetHookBeforePeripheralWrite<byte>(rcc, (v, off) =>
                { written(off & ~3L, (uint)v << (int)(8 * (off & 3)), 0xFFu << (int)(8 * (off & 3))); return v; });
        }

        public void Reset()
        {
            foreach(var g in gates)
            {
                machine.SystemBus.SetPeripheralEnabled(g.Unit, false);
            }
        }

        public void RccWrite(long offset, uint value, uint lanes)
        {
            foreach(var g in gates.Where(g => g.Offset == offset && (g.Mask & lanes) != 0))
            {
                machine.SystemBus.SetPeripheralEnabled(g.Unit, (value & g.Mask) != 0);
            }
        }

        private class Gate
        {
            public long Offset;
            public uint Mask;
            public IPeripheral Unit;
        }

        private readonly IMachine machine;
        private readonly string units;
        private readonly List<Gate> gates = new List<Gate>();
    }
}
