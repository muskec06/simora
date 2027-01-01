// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the clocks an STM32 runs at, from what the firmware writes to the RCC. Renode's SysTick, timers and UARTs count at a
// frequency written in the platform; this model computes them at each write (clock source, PLL, AHB and APB prescalers, the timers'
// factor) and gives them to those units.
//   clockTree: Miscellaneous.SimoraClockTree @ sysbus 0xDFF60000 { family: "f4" }
//   sysbus.clockTree Attach <crystal in Hz> <true: set the units, false: only watch> "timer1:2 timer2:1 usart1:2 ..." (unit:APB)
//   sysbus.clockTree Report -> "<core Hz> <timers of APB1> <timers of APB2> <1: the crystal was used> <crystal Hz>" of the clock held longest
// Sources: RM0008 7.3 (F1), RM0383 and RM0390 6.3 (F4), RM0410 5.3 (F7), RM0351 6.4 (L4), RM0440 7.4 (G4), RM0444 5.4 (G0), RM0490 (C0),
// RM0433 8.7 (H7). Not modelled: oscillator start times, the switch to the HSI on a wake-up from STOP or by clock security, SysTick from
// HCLK / 8, UARTs of the H7 on PLL2 or PLL3. The core's clock also goes to PowerTime.cs, which sets the instruction rate.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraClockTree : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraClockTree(IMachine machine, string family)
        {
            this.machine = machine;
            this.family = family;
        }

        public long Size => 4;

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        // Once, after the platform is complete and before the firmware runs.
        public void Attach(ulong crystal, bool drive, string units)
        {
            hse = crystal;
            this.drive = drive;
            this.units = units;
            machine.TryGetByName("sysbus.rcc", out rcc);
            Watch();
            atReset = now = Compute();
            Apply();
        }

        // After Attach, and again after a snapshot was loaded: hooks are not in it.
        public void Watch()
        {
            // Renode keeps one write hook per unit, the last one set: the models that watched the RCC before hear of a write from here.
            var others = new[] { "iwdg" }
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
            if(family == "f4")       // the HAL reads DCKCFGR2 back for the next choice in it; the read hook too is one per unit, so the reset flags come from here
            {
                IPeripheral iwdg;
                var flags = machine.TryGetByName("sysbus.iwdg", out iwdg)
                    ? (Func<long, uint, uint>)Delegate.CreateDelegate(typeof(Func<long, uint, uint>), iwdg, "RccRead") : (off, v) => v;
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(rcc, (v, off) => off == 0x88 && usbBits[0] != 0 ? usbBits[0] : off == 0x94 ? usbBits[1] : flags(off, v));
            }
            machine.SystemBus.SetHookBeforePeripheralWrite<uint>(rcc, (v, off) => { written(off, v, 0xFFFFFFFF); return v; });
            machine.SystemBus.SetHookBeforePeripheralWrite<ushort>(rcc, (v, off) =>
                { written(off & ~3L, (uint)v << (int)(8 * (off & 3)), 0xFFFFu << (int)(8 * (off & 3))); return v; });
            machine.SystemBus.SetHookBeforePeripheralWrite<byte>(rcc, (v, off) =>
                { written(off & ~3L, (uint)v << (int)(8 * (off & 3)), 0xFFu << (int)(8 * (off & 3))); return v; });
        }

        public void Reset()
        {
            Array.Clear(usbBits, 0, usbBits.Length);
            if(atReset != null)
            {
                Change(atReset);
            }
        }

        public ulong Core => now.Core;       // SysTick
        public ulong Hclk => now.Hclk;
        public ulong Sysclk => now.Sys;

        // The 48 MHz of the USB unit; -1: not known.
        public double Usb
        {
            get
            {
                var source = (double)(Bits(4, 22, 1) == 1 ? hse : Hsi);
                if(family == "f4")      // PLL output Q, or on the F446 with CK48MSEL output P of PLLSAI (RM0390 6.3.2, 6.3.23 and 6.3.25)
                {
                    return (usbBits[1] >> 27 & 1) == 1
                        ? source * (usbBits[0] >> 6 & 0x1FF) / Math.Max(1, usbBits[0] & 0x3F) / (2 * ((usbBits[0] >> 16 & 3) + 1))
                        : source * Bits(4, 6, 9) / Math.Max(1, Bits(4, 0, 6)) / Math.Max(2, Bits(4, 24, 4));
                }
                if(family == "f1")      // USBPRE: the PLL / 1.5 or as it is (RM0008 7.3.2)
                {
                    source = Bits(4, 16, 1) == 1 ? hse / (Bits(4, 17, 1) + 1.0) : Hsi / 2.0;
                    return source * Math.Min(Bits(4, 18, 4) + 2, 16) / (Bits(4, 22, 1) == 1 ? 1 : 1.5);
                }
                if(family == "l4" || family == "g4")      // CLK48SEL of CCIPR: HSI48 (none on the L476), PLLSAI1 output Q (L4), PLL output Q, MSI (L4) (RM0351 6.4.28, RM0440 7.4.27)
                {
                    var msi = Msi[Math.Min(11, Bits(0, 3, 1) == 1 ? Bits(0, 4, 4) : Bits(0x94, 8, 4))];
                    var input = (double)Select(Bits(0x0C, 0, 2), 0, family == "l4" ? msi : 0, Hsi, hse) / (Bits(0x0C, 4, family == "l4" ? 3 : 4) + 1);
                    var sai = family == "l4" ? 0x10 : 0x0C;
                    switch(Bits(0x88, 26, 2))
                    {
                    case 0: return Bits(0x98, 0, 1) * 48e6;
                    case 1: return input * Bits(sai, 8, 7) / (2 * (Bits(sai, 21, 2) + 1));
                    case 2: return input * Bits(0x0C, 8, 7) / (2 * (Bits(0x0C, 21, 2) + 1));
                    default: return msi;
                    }
                }
                if(family == "g0" || family == "c0")      // USBSEL of CCIPR2: HSI48, HSE, PLL output Q (RM0444 5.4.22, RM0490 6.4.19)
                {
                    switch(Bits(0x58, 12, family == "g0" ? 2 : 1))
                    {
                    case 0: return Bits(0, 22, 1) * 48e6;
                    case 1: return hse;
                    default: return (double)Select(Bits(0x0C, 0, 2), 0, 0, Hsi, hse) * Bits(0x0C, 8, 7) / (Bits(0x0C, 4, 3) + 1) / (Bits(0x0C, 25, 3) + 1);
                    }
                }
                return -1;
            }
        }

        // The clock of I2C unit n: its APB, SYSCLK or the HSI.
        public ulong I2c(int n)
        {
            if(family == "h7")
            {
                return n == 4 ? now.Pclk1 : Select(Reg(0x54) >> 12 & 3, now.Pclk1, now.Pclk1, Hsi, 4000000);
            }
            if(family == "f1" || family == "f4")
            {
                return now.Pclk1;
            }
            var bits = family == "f7" ? Reg(0x90) >> (14 + 2 * n) : Reg(CcipR) >> (10 + 2 * n);
            return Select(bits & 3, now.Pclk1, now.Sys, Hsi, now.Pclk1);
        }

        public string Report()
        {
            Held();
            var most = held.OrderByDescending(h => h.Value).First().Key;
            return most + (crystalUsed ? " 1 " : " 0 ") + hse.ToString(CultureInfo.InvariantCulture);
        }

        public void RccWrite(long offset, uint value, uint lanes)
        {
            at = offset;
            var old = rcc.ReadDoubleWord(offset);
            newValue = (old & ~lanes) | (value & lanes);
            if(family == "f4" && (offset == 0x88 || offset == 0x94))      // PLLSAICFGR and DCKCFGR2 of the F446: Renode's RCC does not keep them
            {
                usbBits[offset == 0x88 ? 0 : 1] = newValue = ((offset == 0x88 ? usbBits[0] : usbBits[1]) & ~lanes) | (value & lanes);
            }
            var next = Compute();
            at = -1;
            if(!next.Same(now))
            {
                Change(next);
            }
        }

        private void Change(Clocks next)
        {
            Held();
            now = next;
            Apply();
        }

        private void Held()
        {
            var time = machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds;
            var key = $"{now.Core} {now.Timer1} {now.Timer2}";
            held[key] = (held.TryGetValue(key, out var v) ? v : 0) + (double)time - since;
            since = (double)time;
        }

        private uint Reg(long offset) => offset == at ? newValue : rcc.ReadDoubleWord(offset);

        private uint Bits(long offset, int low, int count) => Reg(offset) >> low & ((1u << count) - 1);

        private static ulong Select(uint which, params ulong[] clocks) => clocks[Math.Min(which, clocks.Length - 1)];

        // AHB: codes 8 to 15 divide by 2, 4, 8, 16, 64, 128, 256, 512. APB: codes 4 to 7 by 2, 4, 8, 16.
        private static ulong Ahb(uint code) => code < 8 ? 1u : 1ul << (int)(code < 12 ? code - 7 : code - 6);

        private static ulong Apb(uint code) => code < 4 ? 1u : 1ul << (int)(code - 3);

        private Clocks Compute()
        {
            var c = new Clocks();
            uint sw;
            ulong pll = 0, div1, div2;
            bool fromCrystal = false;
            switch(family)
            {
            case "f1":
                sw = Bits(4, 0, 2);
                fromCrystal = Bits(4, 16, 1) == 1;
                pll = (fromCrystal ? hse / (Bits(4, 17, 1) + 1) : Hsi / 2) * Math.Min(Bits(4, 18, 4) + 2, 16);
                c.Sys = Select(sw, Hsi, hse, pll);
                fromCrystal = sw == 1 || (sw == 2 && fromCrystal);
                c.Hclk = c.Sys / Ahb(Bits(4, 4, 4));
                div1 = Apb(Bits(4, 8, 3));
                div2 = Apb(Bits(4, 11, 3));
                break;
            case "f4":
            case "f7":
                sw = Bits(8, 0, 2);
                fromCrystal = Bits(4, 22, 1) == 1;
                pll = (fromCrystal ? hse : Hsi) * Bits(4, 6, 9) / Math.Max(1, Bits(4, 0, 6));
                c.Sys = Select(sw, Hsi, hse, pll / (2 * (Bits(4, 16, 2) + 1)), pll / Math.Max(2, Bits(4, 28, 3)));
                fromCrystal = sw == 1 || (sw >= 2 && fromCrystal);
                c.Hclk = c.Sys / Ahb(Bits(8, 4, 4));
                div1 = Apb(Bits(8, 10, 3));
                div2 = Apb(Bits(8, 13, 3));
                break;
            case "l4":
            case "g4":
                var msi = Msi[Math.Min(11, Bits(0, 3, 1) == 1 ? Bits(0, 4, 4) : Bits(0x94, 8, 4))];
                sw = Bits(8, 0, 2);
                var source = Bits(0x0C, 0, 2);
                fromCrystal = source == 3;
                pll = Select(source, 0, family == "l4" ? msi : 0, Hsi, hse) * Bits(0x0C, 8, 7)
                      / (Bits(0x0C, 4, family == "l4" ? 3 : 4) + 1) / (2 * (Bits(0x0C, 25, 2) + 1));
                c.Sys = Select(sw, family == "l4" ? msi : Hsi, Hsi, hse, pll);
                fromCrystal = sw == 2 || (sw == 3 && fromCrystal);
                c.Hclk = c.Sys / Ahb(Bits(8, 4, 4));
                div1 = Apb(Bits(8, 8, 3));
                div2 = Apb(Bits(8, 11, 3));
                break;
            case "g0":
            case "c0":
                sw = Bits(8, 0, 3);
                var hsisys = Hsi >> (int)Bits(0, 11, 3);
                if(family == "g0")
                {
                    fromCrystal = Bits(0x0C, 0, 2) == 3;
                    pll = Select(Bits(0x0C, 0, 2), 0, 0, Hsi, hse) * Bits(0x0C, 8, 7) / (Bits(0x0C, 4, 3) + 1) / (Bits(0x0C, 29, 3) + 1);
                }
                c.Sys = Select(sw, hsisys, hse, family == "g0" ? pll : 48000000, 32000, 32768);
                fromCrystal = sw == 1 || (sw == 2 && fromCrystal);
                if(family == "c0")
                {
                    c.Sys /= Bits(0, 2, 3) + 1;
                }
                c.Hclk = c.Sys / Ahb(Bits(8, 8, 4));
                div1 = div2 = Apb(Bits(8, 12, 3));
                break;
            default:   // h7
                sw = Bits(0x10, 0, 3);
                var hsi = Hsi >> (int)Bits(0, 3, 2);
                fromCrystal = Bits(0x28, 0, 2) == 2;
                double vco = (double)Select(Bits(0x28, 0, 2), hsi, 4000000, hse, 0) / Math.Max(1, Bits(0x28, 4, 6))
                             * (Bits(0x30, 0, 9) + 1 + (Bits(0x2C, 0, 1) == 1 ? Bits(0x34, 3, 13) / 8192.0 : 0));
                c.Sys = Select(sw, hsi, 4000000, hse, (ulong)Math.Round(vco / (Bits(0x30, 9, 7) + 1)));
                fromCrystal = sw == 2 || (sw == 3 && fromCrystal);
                c.Core = c.Sys / Ahb(Bits(0x18, 8, 4));
                c.Hclk = c.Core / Ahb(Bits(0x18, 0, 4));
                div1 = Apb(Bits(0x1C, 4, 3));
                div2 = Apb(Bits(0x1C, 8, 3));
                break;
            }
            crystalUsed |= fromCrystal;
            if(family != "h7")
            {
                c.Core = c.Hclk;
            }
            c.Pclk1 = c.Hclk / div1;
            c.Pclk2 = c.Hclk / div2;
            var times4 = family == "f4" || family == "f7" ? Bits(0x8C, 24, 1) == 1 : family == "h7" && Bits(0x10, 15, 1) == 1;   // TIMPRE
            c.Timer1 = Math.Min(c.Hclk, c.Pclk1 * (times4 ? 4u : 2u));
            c.Timer2 = Math.Min(c.Hclk, c.Pclk2 * (times4 ? 4u : 2u));
            c.Uarts = family == "h7" ? Bits(0x54, 0, 6) : family == "f7" ? Bits(0x90, 0, 16) : family == "f1" || family == "f4" ? 0 : Bits(CcipR, 0, 12);
            return c;
        }

        private ulong Uart(int n, ulong pclk)
        {
            if(family == "h7")
            {
                return Select(now.Uarts >> (n == 1 || n == 6 ? 3 : 0) & 7, pclk, pclk, pclk, Hsi, 4000000, 32768);
            }
            if(n == 0)   // no choice: its APB
            {
                return pclk;
            }
            return Select(now.Uarts >> 2 * (n - 1) & 3, pclk, now.Sys, Hsi, 32768);
        }

        public void Speed()     // the instruction rate, also when the scenario's own clocks drive the units
        {
            if(machine.TryGetByName("sysbus.powerTime", out IPeripheral speed) && now.Core != 0)
            {
                speed.GetType().GetMethod("Clock").Invoke(speed, new object[] { now.Core });
            }
        }

        private void Apply()
        {
            Speed();
            if(!drive || now.Hclk == 0)
            {
                return;
            }
            machine.TryGetByName("sysbus.nvic", out IPeripheral nvic);
            Set(nvic, "Frequency", now.Core);
            if(machine.TryGetByName("sysbus.dwt", out IPeripheral dwt))
            {
                dwt.GetType().GetMethod("Clock").Invoke(dwt, new object[] { now.Core });
            }
            foreach(var unit in units.Split(' '))
            {
                var t = unit.Split(':');
                if(!machine.TryGetByName("sysbus." + t[0], out IPeripheral p))
                {
                    continue;
                }
                var second = t[1] == "2";
                if(t[0].StartsWith("timer"))
                {
                    var hz = second ? now.Timer2 : now.Timer1;
                    Clock((LimitTimer)p, hz);
                    foreach(var channel in (Array)Field(p, "channels"))     // the compare channels are timers of their own
                    {
                        foreach(var f in channel.GetType().GetFields(All).Where(f => typeof(LimitTimer).IsAssignableFrom(f.FieldType)))
                        {
                            Clock((LimitTimer)f.GetValue(channel), hz);
                        }
                    }
                }
                else if(t[0] == "adc1")
                {
                    Set(p, "TimerHz", (long)now.Timer1);
                }
                else
                {
                    var number = int.Parse(new string(t[0].Where(char.IsDigit).ToArray()));
                    number = t[0].StartsWith("lpuart") ? 7 - number : family == "g0" && number > 3 ? 0 : number;   // CCIPR: LPUART1SEL 11:10, LPUART2SEL 9:8
                    var hz = (uint)Uart(number, second ? now.Pclk2 : now.Pclk1);
                    Find(p, "frequency").SetValue(p, hz);
                    if(Find(p, "baudrate") != null && ((IDoubleWordPeripheral)p).ReadDoubleWord(8) is uint brr && brr != 0)
                    {
                        ((IDoubleWordPeripheral)p).WriteDoubleWord(8, brr);   // the model keeps the rate it computed at the last write of BRR
                    }
                }
            }
        }

        private static void Clock(LimitTimer timer, ulong hz)
        {
            Find(timer, "initialFrequency").SetValue(timer, hz);   // what a reset of the machine puts back
            timer.Frequency = hz;
        }

        private static void Set(object o, string property, object value) => o.GetType().GetProperty(property).SetValue(o, value);

        private static object Field(object o, string name) => Find(o, name).GetValue(o);

        private static FieldInfo Find(object o, string name)
        {
            for(var t = o.GetType(); t != null; t = t.BaseType)
            {
                if(t.GetField(name, All) is FieldInfo f)
                {
                    return f;
                }
            }
            return null;
        }

        private ulong Hsi => family == "f1" ? 8000000u : family == "h7" ? 64000000u : family == "c0" ? 48000000u : 16000000u;
        private long CcipR => family == "g0" || family == "c0" ? 0x54 : 0x88;

        private class Clocks
        {
            public ulong Sys, Core, Hclk, Pclk1, Pclk2, Timer1, Timer2;
            public uint Uarts;

            public bool Same(Clocks o) => Sys == o.Sys && Core == o.Core && Hclk == o.Hclk && Pclk1 == o.Pclk1 && Pclk2 == o.Pclk2
                && Timer1 == o.Timer1 && Timer2 == o.Timer2 && Uarts == o.Uarts;
        }

        private const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly;
        // RM0351 6.4.1, MSIRANGE
        private static readonly ulong[] Msi = { 100000, 200000, 400000, 800000, 1000000, 2000000, 4000000, 8000000, 16000000, 24000000, 32000000, 48000000 };

        private readonly IMachine machine;
        private readonly string family;
        private readonly Dictionary<string, double> held = new Dictionary<string, double>();
        private IDoubleWordPeripheral rcc;
        private Clocks now, atReset;
        private ulong hse;
        private readonly uint[] usbBits = new uint[2];
        private bool drive, crystalUsed;
        private string units = "";
        private double since;
        private long at = -1;
        private uint newValue;
    }
}
