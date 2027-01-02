// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: hears SPI bytes that no part of the board gets, and which pins were low then: a firmware whose part is missing from the scenario
// reads FFh and nothing else tells why. renode.py loads it last, when every part sits on its bus:
//   spiNobody: Miscellaneous.SimoraSpiNobody @ sysbus 0xDFF20000
//   sysbus.spiNobody Listen true
// Each SPI unit without a part gets a listener; SocketSPI.cs hands over the bytes of a bus with parts while none of them is selected.
// Told in the log at the 1st, 2nd, 4th, 8th ... byte of a bus (the last line counts; renode.py spi_nobody() reads it):
//   nobody on SPI: spi1 64 gpioPortA:4=64/8 gpioPortB:0=12/1
// bus, bytes so far, and for each pin that the firmware has driven high before: bytes sent while it was low / times it fell for them.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.Structure;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.SPI;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraSpiNobody : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraSpiNobody(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 0x10;

        // units: false when MOSI and MISO are wired together on the board, which the unit's own model answers without a part.
        public void Listen(bool units)
        {
            foreach(var port in machine.GetPeripheralsOfType<INumberedGPIOOutput>())
            {
                var name = Name((IPeripheral)port);
                if(!Regex.IsMatch(name, "^gpio(Port[A-K]|[0-9])$"))
                {
                    continue;
                }
                foreach(var line in port.Connections)
                {
                    var pin = new Pin { Name = name + ":" + line.Key };
                    pins.Add(pin);
                    ((GPIO)line.Value).AddStateChangedHook(pin.Changed);
                }
            }
            if(!units)
            {
                return;
            }
            foreach(var unit in machine.GetPeripheralsOfType<IPeripheral>().ToArray())
            {
                var name = Name(unit);
                if(!Regex.IsMatch(name, "^(lp|q)?spi[0-9]+$|^(usci|sercom)[0-9]+$"))   // no FLEXSPI and other flash controllers
                {
                    continue;
                }
                if(unit is IPeripheralContainer<ISPIPeripheral, NullRegistrationPoint> one && !one.Children.Any())
                {
                    one.Register(new Listener(this, name), NullRegistrationPoint.Instance);
                }
                else if(unit is IPeripheralContainer<ISPIPeripheral, NumberRegistrationPoint<int>> many && !many.Children.Any())
                {
                    many.Register(new Listener(this, name), new NumberRegistrationPoint<int>(0));
                }
            }
        }

        public void Byte(string bus)
        {
            Bus b;
            if(!buses.TryGetValue(bus, out b))
            {
                buses[bus] = b = new Bus();
            }
            b.Bytes++;
            foreach(var p in pins)
            {
                if(!p.Low)
                {
                    continue;
                }
                Count c;
                if(!b.Of.TryGetValue(p.Name, out c))
                {
                    b.Of[p.Name] = c = new Count();
                }
                c.Bytes++;
                if(c.Fall != p.Falls)
                {
                    c.Fall = p.Falls;
                    c.Times++;
                }
            }
            if((b.Bytes & (b.Bytes - 1)) == 0)
            {
                this.Log(LogLevel.Warning, "nobody on SPI: {0} {1}{2}", bus, b.Bytes, string.Concat(b.Of.Select(o => " " + o.Key + "=" + o.Value.Bytes + "/" + o.Value.Times)));
            }
        }

        public void Reset() { }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value) { }

        private string Name(IPeripheral p)
        {
            string name;
            return machine.TryGetAnyName(p, out name) ? name.Substring(name.LastIndexOf('.') + 1) : "";
        }

        private readonly List<Pin> pins = new List<Pin>();
        private readonly Dictionary<string, Bus> buses = new Dictionary<string, Bus>();
        private readonly IMachine machine;

        private class Pin
        {
            public void Changed(bool high)
            {
                Low = !high;
                Falls += high ? 0 : 1;
            }

            public string Name;
            public bool Low;       // now, after it was high
            public long Falls;
        }

        private class Count
        {
            public long Bytes, Times, Fall;
        }

        private class Bus
        {
            public long Bytes;
            public readonly Dictionary<string, Count> Of = new Dictionary<string, Count>();
        }

        private class Listener : ISPIPeripheral
        {
            public Listener(SimoraSpiNobody all, string bus)
            {
                this.all = all;
                this.bus = bus;
            }

            public byte Transmit(byte data)
            {
                all.Byte(bus);
                return 0xFF;
            }

            public void FinishTransmission() { }

            public void Reset() { }

            private readonly SimoraSpiNobody all;
            private readonly string bus;
        }
    }
}
