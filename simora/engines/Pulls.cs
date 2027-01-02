// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: an input that nobody drives follows its pull resistor. Renode's GPIO ports leave it low, so a button with a pull-up looked pressed.
//   sysbus.tzpulls Watch "gpioPortA"      the port's mode and pull registers are followed from now on; again after a snapshot, which has no hooks
//   sysbus.tzpulls Drive "gpioPortA" 3 true      a level from outside: it wins from now on, whatever the pull says
// A pin of a part (PinParts.cs) or with a wave (Waves.cs) has its level from there: Told says so once.
// STM32: MODER 0 and PUPDR 1 (offset 0x0C); F1 (RM0008 9.2): CNF 2 with MODE 0, the direction of the pull in ODR, which Renode's port does not take
// for an input, so it is followed here; nRF52840 (PS 6.9): PIN_CNF with DIR 0 and PULL 3; Nuvoton M031 (TRM 6.5): MODE 0 and PUSEL 1 (offset 0x30).
// i.MX RT1064: GDIR 0, the pad in GPIO mode (MUX_MODE 5) and PKE, PUE and PUS not 0 in its SW_PAD_CTL register (fsl_iomuxc.h names the pads' addresses); a keeper is no pull.
using System;
using System.Collections.Generic;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Migrant;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraPulls : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraPulls(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size { get { return 0x100; } }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }

        public void Reset()                        // the chip's registers; what is told from outside stays
        {
            foreach(var p in ports.Values.Where(x => x.AtReset != null))
            {
                p.Up = 0;
                Array.Copy(p.AtReset, p.Regs, p.Regs.Length);
            }
        }

        public void Told(string port, int pin)
        {
            Of(port).Told |= 1u << pin;
        }

        public void Drive(string port, int pin, bool level)
        {
            var p = Of(port);
            p.Told |= 1u << pin;
            p.Gpio.OnGPIO(pin, level);
        }

        public void Watch(string port)
        {
            var p = Of(port);
            var type = p.Gpio.GetType().Name;
            var b = machine.SystemBus.GetRegistrationPoints((IBusPeripheral)p.Gpio).First().Range.StartAddress;
            if(type == "NRF52840_GPIO")
            {
                Registers(p, 32);
                var first = port == "gpio1" ? 0x50000A00UL : 0x50000700UL;
                for(var n = 0; n < 32; n++)
                {
                    Follow(p, n, first + 4 * (ulong)n);
                }
                p.Pulled = n => (p.Regs[n] & 1) == 0 && ((p.Regs[n] >> 2) & 3) == 3;
            }
            else if(type == "STM32F1GPIOPort")
            {
                Registers(p, 3);                   // CRL, CRH, ODR
                Follow(p, 0, b);
                Follow(p, 1, b + 4);
                Follow(p, 2, b + 0xC);
                Hook(p, b + 0x10, v => p.Regs[2] = (p.Regs[2] & ~(v >> 16)) | (v & 0xFFFF));
                Hook(p, b + 0x14, v => p.Regs[2] &= ~(v & 0xFFFF));
                p.Pulled = n => ((p.Regs[n / 8] >> (4 * (n % 8))) & 0xF) == 8 && ((p.Regs[2] >> n) & 1) == 1;
            }
            else if(type == "SimoraImxrtGpio")
            {
                Registers(p, 65);                  // GDIR, SW_MUX_CTL_PAD and SW_PAD_CTL_PAD of each pin
                // The port tells after a write of GDIR: a hook comes before it, and the port takes no level for a pin that is still an output.
                p.Gpio.GetType().GetProperty("Directed").SetValue(p.Gpio, (Action<uint>)(v => { p.Regs[0] = v; Settle(p); }));
                for(var n = 0; n < 32; n++)
                {
                    var pad = ImxrtPad(port[4] - '0', n);
                    if(pad != 0)
                    {
                        Follow(p, 1 + n, pad);
                        Follow(p, 33 + n, pad + (port == "gpio5" ? 0x18UL : 0x1F0UL));
                    }
                }
                p.Pulled = n => (p.Regs[0] >> n & 1) == 0 && (p.Regs[1 + n] & 0xF) == 5 && (p.Regs[33 + n] >> 12 & 3) == 3 && (p.Regs[33 + n] >> 14 & 3) != 0;
            }
            else
            {
                Registers(p, 2);
                Follow(p, 0, b);
                Follow(p, 1, b + (type == "SimoraNumicroGpio" ? 0x30UL : 0xCUL));
                p.Pulled = n => ((p.Regs[0] >> (2 * n)) & 3) == 0 && ((p.Regs[1] >> (2 * n)) & 3) == 1;
            }
            if(p.AtReset == null)
            {
                p.AtReset = (uint[])p.Regs.Clone();
            }
        }

        private static ulong ImxrtPad(int port, int n)          // its SW_MUX_CTL_PAD register; 0: no such pad
        {
            var i = port == 1 ? 42 + n : port == 2 ? 74 + n : port == 4 ? n : port != 3 || n > 27 ? -1 : n < 12 ? 112 + n : n < 18 ? 94 + n : 14 + n;
            return port == 5 ? (n == 0 ? 0x400A8000UL : 0) : i < 0 ? 0 : 0x401F8014UL + 4 * (ulong)i;
        }

        private static void Registers(Port p, int n)
        {
            p.Regs = p.Regs ?? new uint[n];
        }

        private void Follow(Port p, int reg, ulong address)
        {
            if(p.AtReset == null)                  // after a snapshot they are here already
            {
                p.Regs[reg] = machine.SystemBus.ReadDoubleWord(address);
            }
            Hook(p, address, v => p.Regs[reg] = v);
        }

        private void Hook(Port p, ulong address, Action<uint> take)
        {
            machine.SystemBus.AddWatchpointHook(address, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) =>
            {
                take((uint)value);
                Settle(p);
            });
        }

        private static void Settle(Port p)
        {
            for(var n = 0; n < p.Pins; n++)
            {
                var up = p.Pulled(n);
                var bit = 1u << n;
                if(up == ((p.Up & bit) != 0))
                {
                    continue;
                }
                p.Up ^= bit;
                if((p.Told & bit) == 0 && !(p.Regs.Length == 65 && (p.Regs[0] & bit) != 0))
                {
                    p.Gpio.OnGPIO(n, up);
                }
            }
        }

        private Port Of(string name)
        {
            Port p;
            if(!ports.TryGetValue(name, out p))
            {
                IPeripheral per;
                if(!machine.TryGetByName("sysbus." + name, out per))
                {
                    throw new ArgumentException("no peripheral " + name);
                }
                ports[name] = p = new Port { Gpio = (IGPIOReceiver)per, Pins = name.StartsWith("gpioPort") ? 16 : 32 };
            }
            return p;
        }

        private class Port
        {
            public IGPIOReceiver Gpio;
            public int Pins;
            public uint Told, Up;                  // levels that come from outside; pins whose pull-up is on while they are inputs
            public uint[] Regs, AtReset;
            [Transient]
            public Func<int, bool> Pulled;
        }

        private readonly Dictionary<string, Port> ports = new Dictionary<string, Port>();
        private readonly IMachine machine;
    }
}
