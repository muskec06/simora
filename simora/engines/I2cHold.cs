// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a part that holds SDA low (scenario step `fault: {<part>: stuck}`), as one does whose master was reset in the middle of
// a read: it waits for the clocks of the byte it was sending. renode.py loads this file at the first such fault:
//   i2cHold: Miscellaneous.SimoraI2cHold @ sysbus 0xDFF80000
//   sysbus.i2cHold Hold "i2c1" "<needs>" 9         STM32; needs: the text of ChipSetup.cs, from which the pins in use are read
//   sysbus.i2cHold HoldPins "twim0" "gpio0" 26 "gpio0" 27 9          the others: port and pin of SDA, then of SCL
// SDA reads 0 as a GPIO; the controller sees a busy bus (BusHeld in Stm32I2c.cs, Stm32I2cV2.cs, NrfSerial.cs, ImxrtLpi2c.cs). The rising edges that the
// firmware makes on SCL as a GPIO are counted, and after `pulses` of them the part lets go (UM10204 3.1.16: at most nine).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraI2cHold : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        public SimoraI2cHold(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 4;

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value) { }

        // The chip restarted, the part did not: SDA stays low.
        public void Reset()
        {
            foreach(var line in lines)
            {
                line.Idle();
                line.Drive();
            }
        }

        public void Hold(string bus, string needs, int pulses)
        {
            IPeripheral sdaPort, sclPort;
            int sdaPin, sclPin;
            Find(needs, "SDA", out sdaPort, out sdaPin);
            Find(needs, "SCL", out sclPort, out sclPin);
            Take(bus, sdaPort, sdaPin, sclPort, sclPin, pulses);
        }

        public void HoldPins(string bus, string sdaPort, int sdaPin, string sclPort, int sclPin, int pulses)
        {
            IPeripheral sda, scl;
            if(!machine.TryGetByName("sysbus." + sdaPort, out sda) || !machine.TryGetByName("sysbus." + sclPort, out scl))
            {
                throw new ArgumentException("no such port");
            }
            Take(bus, sda, sdaPin, scl, sclPin, pulses);
        }

        private void Take(string bus, IPeripheral sdaPort, int sdaPin, IPeripheral sclPort, int sclPin, int pulses)
        {
            var line = lines.FirstOrDefault(l => l.Bus == bus);
            if(line == null)
            {
                line = new Line { Bus = bus, SdaPort = sdaPort, SdaPin = sdaPin };
                if(sclPort.GetType().Name == "SimoraImxrtGpio")
                {
                    line.Wire = ((INumberedGPIOOutput)sclPort).Connections[sclPin];
                }
                IPeripheral unit;
                if(!machine.TryGetByName("sysbus." + bus, out unit) || unit.GetType().GetProperty("BusHeld") == null)
                {
                    throw new ArgumentException("the model of " + bus + " knows no held bus");
                }
                line.Unit = unit;
                // Renode's port reads an open-drain output back as it was written, whatever holds the line
                var kind = line.SdaPort.GetType().Name;
                var idr = kind == "STM32F1GPIOPort" || kind == "SimoraImxrtGpio" ? 0x8 : 0x10;
                machine.SystemBus.SetHookAfterPeripheralRead<uint>((IBusPeripheral)line.SdaPort, (value, offset) =>
                    offset == idr && line.Left > 0 ? value & ~(1u << line.SdaPin) : value);
                lines.Add(line);
                ((INumberedGPIOOutput)sclPort).Connections[sclPin].Connect(this, lines.Count - 1);
                Func<bool> held = () =>
                {
                    line.Drive();                         // a port that was reset has forgotten the level
                    return line.Left > 0;
                };
                unit.GetType().GetProperty("BusHeld").SetValue(unit, held);
            }
            line.Left = pulses;
            line.Idle();
            line.Drive();
        }

        public void Release(string bus)
        {
            foreach(var line in lines.Where(l => l.Bus == bus && l.Left > 0))
            {
                line.LetGo();
                line.Unit.GetType().GetMethod("StopSeen").Invoke(line.Unit, null);   // SDA rises with SCL high
            }
        }

        public void OnGPIO(int number, bool value)
        {
            var line = lines[number];
            if(line.Left > 0 && value && !line.Scl && --line.Left == 0)
            {
                line.LetGo();
                this.Log(LogLevel.Info, "the part on {0} lets SDA go", line.Bus);
            }
            line.Scl = value;
            line.Drive();
        }

        // The pin of a signal among the alternatives of the needs: the one whose checks hold now.
        private void Find(string needs, string signal, out IPeripheral port, out int pin)
        {
            var need = needs.Split(';').FirstOrDefault(n => n.StartsWith(signal + ":", StringComparison.Ordinal));
            var used = need == null ? null : need.Substring(signal.Length + 1).Split('|').FirstOrDefault(a => a.Split('&').All(Holds));
            if(used == null)
            {
                throw new ArgumentException("no pin is set up as " + signal + " yet");
            }
            var t = used.Split('&')[0].Split(',');
            var at = Hex(t[0]);
            var bit = 0;
            for(var mask = Hex(t[1]); (mask & 1) == 0; mask >>= 1)
            {
                bit++;
            }
            var registered = machine.SystemBus.WhatPeripheralIsAt(at);
            port = registered;
            // MODER has two bits a pin; CRL and CRH of the F1 four, and the check there is the upper CNF bit
            pin = t[1] == t[2] ? bit / 4 + ((at & 4) != 0 ? 8 : 0) : bit / 2;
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
        private readonly List<Line> lines = new List<Line>();

        private class Line
        {
            public string Bus;
            public IPeripheral SdaPort, Unit;
            public int SdaPin, Left;
            public bool Scl;
            public IGPIO Wire;

            // SCL rests high, whatever the port says; the i.MX RT port tells a release only once the pin has been an output, so its
            // first low is no edge there.
            public void Idle()
            {
                Scl = Wire == null || Wire.IsSet;
            }

            public void Drive()
            {
                if(Left > 0)
                {
                    ((IGPIOReceiver)SdaPort).OnGPIO(SdaPin, false);
                }
            }

            public void LetGo()
            {
                Left = 0;
                ((IGPIOReceiver)SdaPort).OnGPIO(SdaPin, true);
            }
        }
    }
}
