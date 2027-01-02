// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a part that holds SDA or SCL low. SDA (scenario step `fault: {<part>: stuck}`), as one does whose master was reset in the middle of
// a read: it waits for the clocks of the byte it was sending. renode.py loads this file at the first such fault:
//   i2cHold: Miscellaneous.SimoraI2cHold @ sysbus 0xDFF80000
//   sysbus.i2cHold Hold "i2c1" "<needs>" 9         STM32; needs: the text of ChipSetup.cs, from which the pins in use are read
//   sysbus.i2cHold HoldPins "twim0" "gpio0" 26 "gpio0" 27 9          the others: port and pin of SDA, then of SCL
// With 0 pulses the part holds SCL (`stretching`), and no clock frees it: only Release.
// Within (an address, a number of bytes): the part lets its address and so many bytes of a transfer through and then holds SCL, until Release or for so many
// microseconds, and then again in its next transfer. The units ask Room at the address (for 0 bytes), before every byte and before a STOP, and go on at StopSeen.
// The line reads 0 as a GPIO; the controller sees a busy bus (BusHeld in Stm32I2c.cs, Stm32I2cV2.cs, NrfSerial.cs, ImxrtLpi2c.cs). The rising edges that the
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

        public void Within(string bus, int address, int after, int us)
        {
            var line = lines.First(l => l.Bus == bus);
            if(line.Unit.GetType().GetProperty("Room") == null) { throw new ArgumentException("the model of " + bus + " knows no part that stops within a transfer"); }
            line.LetGo();
            line.Address = address;
            line.After = after;
            line.Us = us;
            line.Armed = true;
        }

        private int Room(Line line, int address, int done, int want)
        {
            if(line.Held && line.Clock) { return 0; }
            if(want == 0) { line.Served = false; }                      // a transfer begins
            if(!line.Armed || line.Served || address != line.Address) { return want; }
            if(done < line.After) { return Math.Min(want, line.After - done); }
            line.Served = true;
            line.Held = true;
            line.Armed = line.Us > 0;
            line.Drive();
            this.Log(LogLevel.Info, "the part at 0x{0:X2} on {1} holds SCL after {2} bytes", address, line.Bus, done);
            if(line.Us > 0)
            {
                var turn = ++line.Turn;
                machine.ScheduleAction(Antmicro.Renode.Time.TimeInterval.FromMicroseconds((ulong)line.Us), _ => { if(turn == line.Turn && line.Held) { Free(line); } });
            }
            return 0;
        }

        private void Free(Line line)
        {
            line.LetGo();
            line.Unit.GetType().GetMethod("StopSeen").Invoke(line.Unit, null);   // SDA rises with SCL high; after a held SCL the unit that waited goes on alike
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
                line = new Line { Bus = bus, SdaPort = sdaPort, SdaPin = sdaPin, SclPort = sclPort, SclPin = sclPin };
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
                foreach(var port in new[] { line.SdaPort, line.SclPort }.Distinct())
                {
                    var kind = port.GetType().Name;
                    var idr = kind == "STM32F1GPIOPort" || kind == "SimoraImxrtGpio" ? 0x8 : kind == "SimoraSamPort" ? 0x20 : 0x10;
                    machine.SystemBus.SetHookAfterPeripheralRead<uint>((IBusPeripheral)port, (value, offset) =>
                        offset == idr && line.Held && line.Port == port ? value & ~(1u << line.Pin) : value);
                }
                lines.Add(line);
                var index = lines.Count - 1;
                if(sclPort.GetType().Name == "SimoraSamPort")     // its output says nothing of a pin that is let go; the port tells by itself
                {
                    sclPort.GetType().GetMethod("Watch").Invoke(sclPort, new object[] { sclPin, (Action<bool, bool>)((drives, level) => OnGPIO(index, !drives || level)) });
                }
                else { ((INumberedGPIOOutput)sclPort).Connections[sclPin].Connect(this, index); }
                Func<bool> held = () =>
                {
                    line.Drive();                         // a port that was reset has forgotten the level
                    return line.Held;
                };
                unit.GetType().GetProperty("BusHeld").SetValue(unit, held);
                var clock = unit.GetType().GetProperty("ClockHeld");
                var room = unit.GetType().GetProperty("Room");
                if(room != null) { room.SetValue(unit, (Func<int, int, int, int>)((address, done, want) => Room(line, address, done, want))); }
                if(clock != null) { clock.SetValue(unit, (Func<bool>)(() => line.Held && line.Clock)); }
            }
            if(line.Held && line.Clock != (pulses == 0))  // the other line from now on
            {
                line.LetGo();
            }
            line.Clock = pulses == 0;
            line.Armed = false;
            line.Turn++;
            line.Left = pulses;
            line.Held = true;
            line.Idle();
            line.Drive();
        }

        public void Release(string bus)
        {
            foreach(var line in lines.Where(l => l.Bus == bus))
            {
                line.Armed = false;
                line.Turn++;
                if(line.Held) { Free(line); }
            }
        }

        public void OnGPIO(int number, bool value)
        {
            var line = lines[number];
            if(line.Held && !line.Clock && value && !line.Scl && --line.Left == 0)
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
            public IPeripheral SdaPort, SclPort, Unit;
            public int SdaPin, SclPin, Left;
            public int Address, After, Us, Turn;
            public bool Armed, Served;                   // Armed: it will hold SCL within its next transfer
            public bool Scl, Held, Clock;                // Clock: it is SCL that the part holds
            public IPeripheral Port { get { return Clock ? SclPort : SdaPort; } }
            public int Pin { get { return Clock ? SclPin : SdaPin; } }
            public IGPIO Wire;

            // SCL rests high, whatever the port says; the i.MX RT port tells a release only once the pin has been an output, so its
            // first low is no edge there.
            public void Idle()
            {
                Scl = Wire == null || Wire.IsSet;
            }

            public void Drive()
            {
                if(Held)
                {
                    ((IGPIOReceiver)Port).OnGPIO(Pin, false);
                }
            }

            public void LetGo()
            {
                Held = false;
                ((IGPIOReceiver)Port).OnGPIO(Pin, true);
            }
        }
    }
}
