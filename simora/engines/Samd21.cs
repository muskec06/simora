// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: Microchip's SAM D21 for Renode, whose own platform has only a UART, a timer, the ports and an RTC. This file: power manager, oscillators (SYSCTRL), generic clocks
// (GCLK), ports with multiplexer, external interrupts (EIC), flash controller (NVMCTRL), DSU. Samd21Sercom.cs, Samd21Timers.cs and Samd21Signals.cs hold the rest; renode.py
// puts them into one text (model_file) as Renode finds no class across included files. Written from the data sheet Atmel-42181G (09/2015). simora/samd21.py makes the platform.
//
// Strict, as the chip: a unit whose bus clock is off (PM_APBxMASK) reads 0 and ignores writes; one without its generic clock stands still; a pin reaches a unit only
// through PINCFG.PMUXEN and PMUX; PORT.IN reads 0 without PINCFG.INEN. What is missing is said once, as "chip setup: <unit> lacks <what>" (renode.py setup_faults).
// `Strict false` (lenient board): clocks and pins are not asked. Oscillators are stable and registers synchronised at once. Not modelled: PAC write protection (a log
// line), the clock fail detector, clock outputs (GCLK_IO), EEPROM emulation fuses, the security bit.
using System;
using System.Collections.Generic;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.Structure;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.I2C;
using Antmicro.Renode.Peripherals.IRQControllers;
using Antmicro.Renode.Peripherals.Memory;
using Antmicro.Renode.Peripherals.SPI;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    // Registers of 1, 2 and 4 bytes side by side, taken with any width: an access becomes one call for each register that it touches. A write hands over the bytes that were
    // written and their mask (the others are 0, right for the set, clear and toggle registers).
    public class SimoraSamRegs
    {
        public SimoraSamRegs(Func<int, uint> read, Action<int, uint, uint> write, params int[] layout)      // offset, size, offset, size, ...
        {
            this.read = read;
            this.write = write;
            for(var i = 0; i < layout.Length; i += 2) { Add(layout[i], layout[i + 1]); }
        }

        public SimoraSamRegs Many(int first, int size, int count)
        {
            for(var i = 0; i < count; i++) { Add(first + i * size, size); }
            return this;
        }

        public uint Mask { get; private set; }             // the bytes that a read asks for, for registers that change when they are read

        public uint Read(long offset, int width)
        {
            uint value = 0;
            for(var at = (int)offset; at < offset + width;)
            {
                int start;
                if(!starts.TryGetValue(at, out start)) { at++; continue; }
                Mask = 0;
                for(var b = at; b < offset + width && b < start + sizes[start]; b++) { Mask |= 0xFFu << 8 * (b - start); }
                var got = read(start);
                for(; at < offset + width && at < start + sizes[start]; at++) { value |= (got >> 8 * (at - start) & 0xFF) << 8 * (at - (int)offset); }
            }
            return value;
        }

        public void Write(long offset, int width, uint value)
        {
            for(var at = (int)offset; at < offset + width;)
            {
                int start;
                if(!starts.TryGetValue(at, out start)) { at++; continue; }
                uint v = 0, mask = 0;
                for(; at < offset + width && at < start + sizes[start]; at++)
                {
                    v |= (value >> 8 * (at - (int)offset) & 0xFF) << 8 * (at - start);
                    mask |= 0xFFu << 8 * (at - start);
                }
                write(start, v, mask);
            }
        }

        private void Add(int offset, int size)
        {
            sizes[offset] = size;
            for(var i = 0; i < size; i++) { starts[offset + i] = offset; }
        }

        private readonly Func<int, uint> read;
        private readonly Action<int, uint, uint> write;
        private readonly Dictionary<int, int> starts = new Dictionary<int, int>(), sizes = new Dictionary<int, int>();
    }

    // A unit whose registers go through SimoraSamRegs.
    public abstract class SimoraSamUnit : IBytePeripheral, IWordPeripheral, IDoubleWordPeripheral, IKnownSize
    {
        public virtual long Size { get { return 0x400; } }
        public byte ReadByte(long offset) { return (byte)Registers.Read(offset, 1); }
        public ushort ReadWord(long offset) { return (ushort)Registers.Read(offset, 2); }
        public uint ReadDoubleWord(long offset) { return Registers.Read(offset, 4); }
        public void WriteByte(long offset, byte value) { Registers.Write(offset, 1, value); }
        public void WriteWord(long offset, ushort value) { Registers.Write(offset, 2, value); }
        public void WriteDoubleWord(long offset, uint value) { Registers.Write(offset, 4, value); }
        public abstract void Reset();

        protected static uint Merge(uint old, uint value, uint mask) { return (old & ~mask) | (value & mask); }
        protected SimoraSamRegs Registers;
    }

    // PM at 0x000, SYSCTRL at 0x400, GCLK at 0x800 of the block that begins at 0x40000400; and what all units share: clocks, pins, events, DMA requests, sleep.
    public class SimoraSamSys : SimoraSamUnit
    {
        // pins: "SERCOM0.0=A8:2,A4:3;EXTINT2=A2:0;..." every pin a signal can be on, with its number in PMUX
        public SimoraSamSys(IMachine machine, NVIC nvic, string pins, MappedMemory fuses, ulong xosc = 0, bool xosc32 = true)
        {
            this.machine = machine;
            this.nvic = nvic;
            this.fuses = fuses;
            this.xosc = xosc;
            this.xosc32 = xosc32;
            PM = new GPIO();
            IRQ = new GPIO();
            foreach(var entry in pins.Split(new[] { ';' }, StringSplitOptions.RemoveEmptyEntries))
            {
                var kv = entry.Split('=');
                signals[kv[0]] = kv[1].Split(',').Select(p => { var a = p.Split(':'); return Tuple.Create(a[0][0] - 'A', int.Parse(a[0].Substring(1)), int.Parse(a[1])); }).ToArray();
            }
            Registers = new SimoraSamRegs(Read, Write, 0x00, 1, 0x01, 1, 0x08, 1, 0x09, 1, 0x0A, 1, 0x0B, 1, 0x14, 4, 0x18, 4, 0x1C, 4, 0x20, 4, 0x34, 1, 0x35, 1, 0x36, 1, 0x38, 1,
                0x400, 4, 0x404, 4, 0x408, 4, 0x40C, 4, 0x410, 2, 0x414, 2, 0x418, 4, 0x41C, 1, 0x420, 4, 0x424, 2, 0x428, 4, 0x42C, 4, 0x430, 1, 0x434, 4, 0x43C, 2, 0x440, 4,
                0x444, 1, 0x448, 4, 0x44C, 4, 0x450, 1, 0x800, 1, 0x801, 1, 0x802, 2, 0x804, 4, 0x808, 4, 0xBFC, 4);
            Factory();
            PowerUp();
        }

        private void Factory()                      // the rows of a new chip: user row (table 9-4), calibration (table 9-5; the values are this model's), serial number
        {
            Action<long, uint> put = (at, v) => { if(fuses.ReadDoubleWord(at) == 0) { fuses.WriteDoubleWord(at, v); } };
            put(0x4000, 0xD8E0C7FF);
            put(0x4004, 0xFFFFFC5A);
            for(var at = 0x4008; at < 0x4100; at += 4) { put(at, 0xFFFFFFFF); }
            put(0x6020, 5u << 27);                                        // ADC LINEARITY, its low five bits
            put(0x6024, 3u << 3 | 32u << 6 | 5u << 13 | 29u << 18 | 3u << 23 | 31u << 26);
            put(0x6028, 0xFFFFFE00);
            put(0x6030, 25 | 85u << 12);                                  // temperature log (36.9.8.3): 25 and 85 degrees, 1.000 V at both,
            put(0x6034, 2732u << 8 | 3321u << 20);                        // and what the ADC reads there by table 36-36: (0.667 V + 2.4 mV a degree) * 4096
            put(0xA00C, 0x53494D4F);
            put(0xA040, 0x52410021);
            put(0xA044, 0x00000018);
            put(0xA048, 0xFF000001);
        }

        public override long Size { get { return 0xC00; } }
        public bool Strict { get; set; } = true;
        public GPIO IRQ { get; private set; }              // SYSCTRL
        public GPIO PM { get; private set; }
        public event Action ClocksChanged, PinsChanged, WentDown, Woke;
        public event Action<int, int> PinChanged;          // port, pin: the line has another level
        public double Vdd { get; private set; } = 3.3;

        // --- what the units use ---

        public void Attach()     // the platform is complete: a software reset (AIRCR) and the sleep bits (SCR) are seen at the NVIC
        {
            machine.SystemBus.SetHookBeforePeripheralWrite<uint>(nvic, (v, off) =>
            {
                if(off == 0xD0C && v >> 16 == 0x05FA && (v & 4) != 0) { cause = SystemReset; }
                if(off == 0xD10) { deepSleep = (v & 4) != 0; return v & ~4u; }       // Renode's SysTick would stop at SLEEPDEEP alone
                return v;
            }, new Antmicro.Renode.Core.Range(0xD0C, 8));
            machine.SystemBus.SetHookAfterPeripheralRead<uint>(nvic, (v, off) => off == 0xD10 && deepSleep ? v | 4u : v, new Antmicro.Renode.Core.Range(0xD10, 4));
            var cpu = Cpu();
            if(cpu == null) { Tell(); return; }
            cpu.AddHookAtWfiStateChange(OnWfi);
            machine.SystemBus.SetHookAfterPeripheralRead<uint>(nvic, (v, off) => { Waits(cpu); return v; }, new Antmicro.Renode.Core.Range(0x18, 4));
            Tell();
        }

        // Arduino's delay() asks SysTick for the time some three million times a second, which takes Renode ten seconds. While the firmware does nothing else, each of these
        // reads lets a two hundredth of the wait so far pass, at most 10 us: a wait ends, and an interrupt comes, late by at most 1.5 % of it and 30 us.
        private void Waits(TranslationCPU cpu)
        {
            polls++;
            var us = Math.Min(10, (polls / 3 + passed) / 200);
            if(us == 0 || !cpu.OnPossessedThread) { return; }
            passed += us;
            cpu.SkipTime(TimeInterval.FromMicroseconds((ulong)us));
        }

        // Firmware that asks the flash controller again and again whether it is ready: the time goes on by `us` at each question.
        public void Pass(double us)
        {
            var cpu = Cpu();
            if(us > 0 && cpu != null && cpu.OnPossessedThread) { cpu.SkipTime(TimeInterval.FromMicroseconds((ulong)Math.Ceiling(us))); }
        }

        public void Sync()                          // the CPU's instructions into the machine's time
        {
            var cpu = Cpu();
            if(cpu != null && cpu.OnPossessedThread) { cpu.SyncTime(); }
        }

        public bool Clocked(IPeripheral unit, char bus, int bit)
        {
            polls = passed = 0;
            if(!Strict || (regs[bus == 'A' ? 0x18 : bus == 'B' ? 0x1C : bus == 'C' ? 0x20 : 0x14] >> bit & 1) != 0) { return true; }
            Lacks(unit, "clock");
            return false;
        }

        // A generic clock in Hz, 0: none. With `unit` the lack is told.
        public double Gclk(int id, IPeripheral unit = null)
        {
            var c = clocks[id];
            var hz = (c & 0x4000) != 0 ? Generator((int)(c >> 8 & 0xF)) : 0;
            if(hz == 0 && !Strict && !down) { return Generator(0); }
            if(hz == 0 && unit != null && !down) { Lacks(unit, "GCLK"); }
            return hz;
        }

        public double Hclk { get { return down ? 0 : Generator(0) / (1 << (int)(regs[0x08] & 7)); } }
        public bool Down { get { return down; } }
        public bool Deep { get { return deepSleep; } }

        public void Lacks(IPeripheral unit, string what)
        {
            var name = machine.GetLocalName(unit);
            if(said.Add(name + what)) { this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", name, what); }
        }

        public void Once(string what) { if(said.Add(what)) { this.Log(LogLevel.Error, "Simora: {0}", what); } }

        public void AddPort(int port, SimoraSamPort gpio) { ports[port] = gpio; }
        public SimoraSamPort Port(int port) { return ports[port]; }
        public void Pins() { if(PinsChanged != null) { PinsChanged(); } }
        public void Edge(int port, int pin) { if(PinChanged != null) { PinChanged(port, pin); } }

        public IEnumerable<Tuple<int, int, int>> On(string signal)       // the pins that carry a signal now
        {
            Tuple<int, int, int>[] all;
            return signals.TryGetValue(signal, out all) ? all.Where(p => ports[p.Item1] != null && ports[p.Item1].Function(p.Item2) == p.Item3) : Enumerable.Empty<Tuple<int, int, int>>();
        }

        public bool HasPin(string signal) { return !Strict || On(signal).Any(); }
        public bool Carries(string signal, int port, int pin) { return On(signal).Any(p => p.Item1 == port && p.Item2 == pin); }
        public bool Heard(string signal) { return On(signal).Any(p => ports[p.Item1].Connections[p.Item2].IsConnected); }
        public bool InputHigh(string signal) { return On(signal).Any(p => ports[p.Item1].Level(p.Item2)); }
        public void Drive(string signal, bool level) { foreach(var p in On(signal)) { ports[p.Item1].Carry(p.Item2, level); } }

        // I2C has open drains, and the lines have pull-ups on the board.
        public bool IsI2c(int port, int pin) { return i2c.Any(s => Carries(s + ".0", port, pin) || Carries(s + ".1", port, pin)); }
        public void OnI2c(string unit, bool yes) { if(yes ? i2c.Add(unit) : i2c.Remove(unit)) { Pins(); } }

        // Events (EVSYS): a unit's generator by its number, a unit's action by the number of the user
        public readonly Dictionary<int, Action<bool>> Users = new Dictionary<int, Action<bool>>();
        public Action<int, bool, bool> Route;
        public void Happens(int generator) { if(Route != null) { Route(generator, true, false); } }
        public void Line(int generator, bool up) { if(Route != null) { Route(generator, up, true); } }
        public readonly HashSet<int> Slaves = new HashSet<int>();                  // TC5 and TC7 as upper halves

        // DMA requests by their trigger number: a line that a unit holds, or a pulse
        public readonly Dictionary<int, Func<bool>> Requests = new Dictionary<int, Func<bool>>();
        public event Action Asked;
        public void Ask() { if(Asked != null) { Asked(); } }
        public event Action<int> Struck;
        public void Strike(int trigger) { if(Struck != null) { Struck(trigger); } }
        public Func<int, int, bool> DmaWants = (first, more) => false;             // a channel waits for one of these triggers
        public event Action Rewired, Looks;                                        // such a channel came or went; somebody reads the pins
        public void Rewire() { if(Rewired != null) { Rewired(); } }
        public void Look() { if(Looks != null) { Looks(); } }

        public Func<bool, double> DacVolts;                                        // on its pin or inside the chip; -1: none
        public bool Sensor(int n) { return (regs[0x440] >> 1 + n & 1) != 0; }      // VREF: the temperature sensor, the band gap

        public void Restart(uint flag)
        {
            cause = flag;
            Powered = flag == Bod33Reset;
            machine.RequestReset();
        }

        public uint Cause { get { return regs[0x38]; } }
        public bool Powered { get; private set; }            // the reset is one of the supply: also the RTC and the 32 kHz oscillators begin again
        public uint Fuse(int word) { return fuses.ReadDoubleWord(0x4000 + 4 * word); }        // the user row

        public string Report()                      // the clocks of a chip that is awake
        {
            var was = down;
            down = false;
            var hz = Generator(0);
            var text = string.Format("{0} {1} {2} {3} {4}", (ulong)Math.Round(Hclk), (ulong)Math.Round(hz / (1 << (int)(regs[0x09] & 7))), (ulong)Math.Round(hz / (1 << (int)(regs[0x0B] & 7))), crystal ? 1 : 0, xosc);
            down = was;
            return text;
        }

        // --- the supply: BOD33 (SYSCTRL 16.8.14) resets the chip or tells; the built-in BOD12 is left out ---

        public void Supply(double volts)
        {
            Vdd = volts;
            if(volts < 1.62) { Once(string.Format(System.Globalization.CultureInfo.InvariantCulture, "VDD is {0} V, this chip is specified from 1.62 V", volts)); }
            Brownout();
        }

        private double BodLevel { get { return 1.437 + 0.034 * (regs[0x434] >> 16 & 0x3F); } }         // tables 36-19 and 36-20, typical: level 7 is 1.675 V, 39 2.77 V, a step 34 mV

        private bool Low(bool already) { return (regs[0x434] & 2) != 0 && Vdd < BodLevel + (already && (regs[0x434] & 4) != 0 ? 0.075 : 0); }

        private void Brownout()
        {
            var bod = regs[0x434];
            var low = Low(bodLow);
            if(low && !bodLow && (bod >> 3 & 3) == 2) { Flag(1u << 10); }
            bodLow = low;
            var hold = low && (bod >> 3 & 3) == 1;
            if(hold == held) { return; }
            held = hold;
            if(held) { this.Log(LogLevel.Warning, "Simora: VDD is {0} V: the brown-out detector (BOD33) holds the chip in reset", Vdd); Restart(Bod33Reset); }
            else { Hold(); }
        }

        public void Hold()                                  // the CPU stands still while the supply keeps the chip in reset
        {
            var cpu = Cpu();
            if(cpu != null && cpu.IsHalted != held) { cpu.IsHalted = held; }
        }

        // --- sleep ---

        private void OnWfi(bool inWfi)
        {
            if(!inWfi)
            {
                if(!down) { return; }
                down = false;
                Tell();
                if(Woke != null) { Woke(); }
                return;
            }
            if(!deepSleep) { return; }
            down = true;
            Tell();
            if(WentDown != null) { WentDown(); }
        }

        // --- clocks ---

        private bool Stays(uint reg) { return !down || (reg & 0x40) != 0; }        // RUNSTDBY of an oscillator; what asks for it is running

        private double Source(int n)
        {
            switch(n)
            {
            case 0: return (regs[0x410] & 2) != 0 && Stays(regs[0x410]) ? xosc : 0;
            case 2: return Generator(1);
            case 3: return 32768;
            case 4: return (regs[0x418] & 2) != 0 && Stays(regs[0x418]) ? 32768 : 0;
            case 5: return xosc32 && (regs[0x414] & 2) != 0 && Stays(regs[0x414]) ? 32768 : 0;
            case 6: return (regs[0x420] & 2) != 0 && Stays(regs[0x420]) ? 8e6 / (1 << (int)(regs[0x420] >> 8 & 3)) : 0;
            case 7: return Dfll();
            case 8: return Dpll();
            default: return 0;
            }
        }

        private double Dfll()
        {
            var c = regs[0x424];
            if((c & 2) == 0 || !Stays(c)) { return 0; }
            if((c & 4) == 0) { return Open(); }                                     // open loop
            if((c & 0x20) != 0) { return 48e6; }                                    // USBCRM: from the frames of a computer that Simora does not have
            var reference = Reference(0);
            return reference == 0 ? Open() : reference * (regs[0x42C] & 0xFFFF);
        }

        // Open loop: 48 MHz with the factory's coarse value and the middle fine value; the data sheet gives no step sizes, 2 % and 0.01 % are a guess.
        private double Open()
        {
            var coarse = (int)(regs[0x428] >> 10 & 0x3F) - (int)(fuses.ReadDoubleWord(0x6024) >> 26);
            var fine = (int)(regs[0x428] & 0x3FF) - 512;
            return 48e6 * Math.Max(0.1, 1 + 0.02 * coarse + 0.0001 * fine);
        }

        private double Reference(int id) { return (clocks[id] & 0x4000) != 0 && id != 0 | (clocks[id] >> 8 & 0xF) != 0 ? Generator((int)(clocks[id] >> 8 & 0xF)) : 0; }

        private double Dpll()
        {
            if((regs[0x444] & 2) == 0 || !Stays(regs[0x444])) { return 0; }
            var b = regs[0x44C];
            var from = (b >> 4 & 3) == 0 ? Source(5) : (b >> 4 & 3) == 1 ? Source(0) / (2 * ((b >> 16 & 0x7FF) + 1)) : Reference(1);
            return from * ((regs[0x448] & 0xFFF) + 1 + (regs[0x448] >> 16 & 0xF) / 16.0);
        }

        public double Generator(int n)
        {
            if(n > 8 || (gens[n] >> 16 & 1) == 0 || depth > 3) { return 0; }
            depth++;
            var hz = Source((int)(gens[n] >> 8 & 0x1F));
            depth--;
            var div = divs[n] >> 8 & (n == 1 ? 0xFFFFu : n == 2 ? 0x1Fu : 0xFFu);
            return (gens[n] >> 20 & 1) != 0 ? hz / Math.Pow(2, div + 1) : hz / Math.Max(1, div);
        }

        private uint Ready()
        {
            uint s = 0x810;                                                       // DFLLRDY: its registers can be written; B33SRDY
            if(Source(0) != 0) { s |= 1; }
            if(xosc32 && (regs[0x414] & 2) != 0) { s |= 2; }
            if((regs[0x418] & 2) != 0) { s |= 4; }
            if((regs[0x420] & 2) != 0) { s |= 8; }
            if((regs[0x424] & 6) == 6 && Reference(0) != 0) { s |= 0xC0; }        // both locks
            if((regs[0x434] & 2) != 0) { s |= 0x200 | (bodLow ? 0x400u : 0); }
            if(Dpll() != 0) { s |= 0x8000; }
            return s;
        }

        private void Flag(uint bits) { regs[0x408] |= bits; Irq(); }
        private void Irq() { IRQ.Set((regs[0x408] & regs[0x404]) != 0); }

        private void Tell()
        {
            var hz = Hclk;
            if(hz > 48.1e6) { Once(string.Format("the CPU's clock is {0:F0} Hz, this chip is specified up to 48 MHz", hz)); }
            if(hz > 0) { crystal = (gens[0] >> 8 & 0x1F) == 0; }
            nvic.Frequency = hz > 0 ? (ulong)Math.Round(hz) : 1;                  // SysTick stands still in STANDBY
            if(Nvm != null) { Nvm.Speed(hz); }
            Speed();
            var now = Ready();
            var rose = now & ~ready;
            ready = now;
            if(rose != 0) { Flag(rose & 0x3FFFF); }
            if(ClocksChanged != null) { ClocksChanged(); }
        }

        public SimoraSamNvm Nvm;

        public void Speed()     // the instruction rate (PowerTime.cs)
        {
            IPeripheral speed;
            if(Hclk > 0 && machine.TryGetByName("sysbus.powerTime", out speed)) { speed.GetType().GetMethod("Clock").Invoke(speed, new object[] { (ulong)Math.Round(Hclk) }); }
        }

        // --- registers ---

        private uint Read(int at)
        {
            switch(at)
            {
            case 0x35: return regs[0x34];
            case 0x400: return regs[0x404];
            case 0x40C: return Ready();
            case 0x450: return Dpll() != 0 ? 0xFu : 0;                            // LOCK, CLKRDY, ENABLE, DIV
            case 0x440: return regs[0x440];
            case 0x800: case 0x801: return 0;
            case 0x802: return clocks[clock] | (uint)clock;
            case 0x804: return gens[gen] | (uint)gen;
            case 0x808: return divs[div] | (uint)div;
            case 0xBFC: return down ? 1u : 0;                                     // not on the chip: for PowerTime.cs
            default: return regs[at];
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            switch(at)
            {
            case 0x34: regs[0x34] &= ~value; return;
            case 0x35: regs[0x34] |= value & 1; return;
            case 0x36: regs[at] &= ~value; return;
            case 0x38: case 0x40C: case 0x450: case 0x801: case 0xBFC: return;
            case 0x400: regs[0x404] &= ~value; Irq(); return;
            case 0x404: regs[0x404] |= value; Irq(); return;
            case 0x408: regs[0x408] &= ~value; Irq(); return;
            case 0x800:                                                          // SWRST: all but what is locked
                if((value & 1) != 0) { Generic(false); Tell(); }
                return;
            case 0x802:
                if((mask & 0xFF) != 0) { clock = (int)Math.Min(value & 0x3F, 0x24); }
                if((mask & 0xFF00) != 0 && (clocks[clock] & 0x8000) == 0) { clocks[clock] = value & 0xCF00; }
                break;
            case 0x804:
                if((mask & 0xFF) != 0) { gen = (int)Math.Min(value & 0xF, 8); }
                gens[gen] = Merge(gens[gen], value, mask & 0x3F1F00);
                if(gen == 0 && Generator(0) == 0) { Once(string.Format("generator 0 has no clock (GENCTRL 0x{0:X}): the chip would stand still", value)); }
                break;
            case 0x808:
                if((mask & 0xFF) != 0) { div = (int)Math.Min(value & 0xF, 8); }
                divs[div] = Merge(divs[div], value, mask & 0xFFFF00);
                break;
            case 0x14: case 0x18: case 0x1C: case 0x20:
                regs[at] = Merge(regs[at], value, mask);
                break;
            case 0x434:
                regs[at] = Merge(regs[at], value, mask);
                Brownout();
                break;
            default:
                regs[at] = Merge(regs[at], value, mask);
                break;
            }
            Tell();
        }

        // --- reset ---

        public override void Reset()
        {
            var why = cause;
            cause = SystemReset;
            down = deepSleep = false;
            uint x32 = regs[0x414], o32 = regs[0x418], ulp = regs[0x41C];        // all the 32 kHz sources go on (table 15-2)
            Clear(why == Bod33Reset);
            if(why != Bod33Reset) { regs[0x414] = x32; regs[0x418] = o32; regs[0x41C] = ulp; }
            regs[0x38] = why;
            Tell();
            bodLow = Low(false);                             // the detector is again what the user row says
            held = bodLow && (regs[0x434] >> 3 & 3) == 1;
            Hold();
        }

        private void PowerUp()
        {
            Clear(true);
            regs[0x38] = 1;
            ready = Ready();
        }

        private void Clear(bool power)
        {
            Array.Clear(regs, 0, regs.Length);
            regs[0x14] = regs[0x18] = regs[0x1C] = 0x7F;
            regs[0x20] = 0x10000;
            regs[0x410] = regs[0x414] = regs[0x424] = regs[0x444] = 0x80;
            regs[0x418] = 0x3F0080;
            regs[0x41C] = 0x1F;
            regs[0x420] = 0x87070382;                                            // OSC8M on, divided by 8
            var fuse = Fuse(0);
            regs[0x434] = (fuse >> 8 & 0x3F) << 16 | (fuse >> 14 & 1) << 1 | (fuse >> 15 & 3) << 3 | (Fuse(1) >> 8 & 1) << 2;
            Generic(power);
            IRQ.Set(false);
        }

        private void Generic(bool all)
        {
            for(var i = 0; i < clocks.Length; i++) { if(all || (clocks[i] & 0x8000) == 0) { clocks[i] = 0; } }
            var locked = new HashSet<uint>(clocks.Where(c => (c & 0x8000) != 0).Select(c => c >> 8 & 0xF));
            for(var i = 0; i < gens.Length; i++) { if(!locked.Contains((uint)i)) { gens[i] = divs[i] = 0; } }
            gens[0] = 0x10600;                                                   // OSC8M
            gens[2] = 0x10300;                                                   // OSCULP32K
            if((clocks[3] & 0x8000) == 0) { clocks[3] = (Fuse(0) >> 25 & 3) != 0 ? 0x4200u : 0x200u; }          // the watchdog
            clock = gen = div = 0;
        }

        private TranslationCPU Cpu() { return machine.SystemBus.GetCPUs().OfType<TranslationCPU>().FirstOrDefault(); }

        public const uint ExternalReset = 0x10, WatchdogReset = 0x20, SystemReset = 0x40, Bod33Reset = 4;

        private readonly IMachine machine;
        private readonly NVIC nvic;
        private readonly MappedMemory fuses;
        private readonly ulong xosc;
        private readonly bool xosc32;
        private readonly uint[] regs = new uint[0xC00], clocks = new uint[0x25], gens = new uint[9], divs = new uint[9];
        private readonly Dictionary<string, Tuple<int, int, int>[]> signals = new Dictionary<string, Tuple<int, int, int>[]>();
        private readonly SimoraSamPort[] ports = new SimoraSamPort[2];
        private readonly HashSet<string> said = new HashSet<string>(), i2c = new HashSet<string>();
        private uint cause = SystemReset, ready;
        private int clock, gen, div, depth, polls, passed;
        private bool down, deepSleep, held, bodLow, crystal;
    }

    // A port group: 32 pins. The connections carry what the pin puts on the line (OUT, or the unit that has the pin); OnGPIO is the outside.
    public class SimoraSamPort : SimoraSamUnit, INumberedGPIOOutput, IGPIOReceiver
    {
        public SimoraSamPort(IMachine machine, SimoraSamSys sys, int port)
        {
            this.sys = sys;
            this.port = port;
            Connections = Enumerable.Range(0, 32).ToDictionary(n => n, n => (IGPIO)new GPIO());
            Registers = new SimoraSamRegs(Read, Write, 0x00, 4, 0x04, 4, 0x08, 4, 0x0C, 4, 0x10, 4, 0x14, 4, 0x18, 4, 0x1C, 4, 0x20, 4, 0x24, 4, 0x28, 4).Many(0x30, 1, 16).Many(0x40, 1, 32);
            sys.AddPort(port, this);
            sys.PinsChanged += Pins;
        }

        public override long Size { get { return 0x80; } }
        public IReadOnlyDictionary<int, IGPIO> Connections { get; private set; }

        public int Function(int n) { return (config[n] & 1) != 0 ? mux[n / 2] >> 4 * (n % 2) & 0xF : -1; }

        public bool Level(int n)       // of the line
        {
            var bit = 1u << n;
            if((config[n] & 1) == 0 && (dir & bit) != 0) { return (output & bit) != 0; }
            if((known & bit) != 0) { return (outside & bit) != 0; }
            if((carried & bit) != 0) { return Connections[n].IsSet; }
            return (config[n] & 4) != 0 ? (output & bit) != 0 : sys.IsI2c(port, n);
        }

        public void Carry(int n, bool level)
        {
            carried |= 1u << n;
            Connections[n].Set(level);
            Look(n);
        }

        public void OnGPIO(int n, bool value)
        {
            if(n < 0 || n > 31) { return; }
            known |= 1u << n;
            outside = value ? outside | 1u << n : outside & ~(1u << n);
            Look(n);
        }

        // For PinParts.cs: tells (whether the pin drives the line, its level) now and at each change.
        public void Watch(int n, Action<bool, bool> told)
        {
            watchers[n] = told;
            told((driven >> n & 1) != 0, (output >> n & 1) != 0);
        }

        public override void Reset()
        {
            dir = output = carried = control = 0;
            Array.Clear(config, 0, 32);
            Array.Clear(mux, 0, 16);
            Refresh(0xFFFFFFFF);
        }

        private uint Read(int at)
        {
            if(at >= 0x40) { return config[at - 0x40]; }
            if(at >= 0x30) { return mux[at - 0x30]; }
            switch(at)
            {
            case 0x00: case 0x04: case 0x08: case 0x0C: return dir;
            case 0x10: case 0x14: case 0x18: case 0x1C: return output;
            case 0x20:
                uint value = 0;
                sys.Look();
                for(var n = 0; n < 32; n++) { if((config[n] & 2) != 0 && Level(n)) { value |= 1u << n; } }
                return value;
            case 0x24: return control;
            default: return 0;
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'B', 3)) { return; }
            uint was;
            if(at >= 0x40) { Configure(at - 0x40, (byte)(value & 0x47), -1); return; }
            if(at >= 0x30)
            {
                mux[at - 0x30] = (byte)value;
                Refresh(3u << 2 * (at - 0x30));
                sys.Pins();
                return;
            }
            switch(at)
            {
            case 0x00: was = dir; dir = Merge(dir, value, mask); Refresh(was ^ dir); return;
            case 0x04: was = dir; dir &= ~value; Refresh(was ^ dir); return;
            case 0x08: was = dir; dir |= value; Refresh(was ^ dir); return;
            case 0x0C: dir ^= value; Refresh(value); return;
            case 0x10: was = output; output = Merge(output, value, mask); Refresh(was ^ output); return;
            case 0x14: was = output; output &= ~value; Refresh(was ^ output); return;
            case 0x18: was = output; output |= value; Refresh(was ^ output); return;
            case 0x1C: output ^= value; Refresh(value); return;
            case 0x24: control = Merge(control, value, mask); return;
            case 0x28:                                         // WRCONFIG: many pins at once
                for(var n = 0; n < 16; n++)
                {
                    if((value >> n & 1) == 0) { continue; }
                    var pin = n + ((value >> 31) != 0 ? 16 : 0);
                    Configure(pin, (value >> 30 & 1) != 0 ? (byte)(value >> 16 & 0x47) : config[pin], (value >> 28 & 1) != 0 ? (int)(value >> 24 & 0xF) : -1);
                }
                return;
            }
        }

        private void Configure(int n, byte value, int function)
        {
            var was = Function(n);
            config[n] = value;
            if(function >= 0) { mux[n / 2] = (byte)(mux[n / 2] & 0xF0 >> 4 * (n % 2) | function << 4 * (n % 2)); }
            Refresh(1u << n);
            if(Function(n) != was) { sys.Pins(); }
        }

        private void Pins()            // a pin that no unit drives any more
        {
            for(var n = 0; n < 32; n++) { if((config[n] & 1) == 0) { carried &= ~(1u << n); } else { Look(n); } }
        }

        private void Refresh(uint which)
        {
            for(var n = 0; n < 32; n++)
            {
                var bit = 1u << n;
                if((which & bit) == 0) { continue; }
                if((config[n] & 1) == 0)
                {
                    carried &= ~bit;
                    var on = (dir & bit) != 0;
                    if(on || (driven & bit) != 0) { Connections[n].Set(on && (output & bit) != 0); }      // an input that was never an output says nothing to the parts
                    driven = on ? driven | bit : driven & ~bit;
                }
                else { driven &= ~bit; }
                Action<bool, bool> told;
                if(watchers.TryGetValue(n, out told)) { told((driven & bit) != 0, (output & bit) != 0); }
                Look(n);
            }
        }

        private void Look(int n)
        {
            var level = Level(n);
            if(level == ((last >> n & 1) != 0)) { return; }
            last ^= 1u << n;
            sys.Edge(port, n);
        }

        private readonly SimoraSamSys sys;
        private readonly int port;
        private readonly byte[] config = new byte[32], mux = new byte[16];
        private readonly Dictionary<int, Action<bool, bool>> watchers = new Dictionary<int, Action<bool, bool>>();
        private uint dir, output, control, outside, known, carried, driven, last;
    }

    // External interrupts: 16 lines and the NMI. Edges and the filter need GCLK_EIC, levels do not (20.6.2.3); WAKEUP says which line ends STANDBY.
    public class SimoraSamEic : SimoraSamUnit
    {
        public SimoraSamEic(IMachine machine, SimoraSamSys sys, NVIC nvic)
        {
            this.nvic = nvic;
            this.sys = sys;
            IRQ = new GPIO();
            Registers = new SimoraSamRegs(Read, Write, 0, 1, 1, 1, 2, 1, 3, 1, 4, 4, 8, 4, 0xC, 4, 0x10, 4, 0x14, 4, 0x18, 4, 0x1C, 4);
            sys.PinChanged += (port, pin) => { for(var n = 0; n <= 16; n++) { if(sys.Carries(n < 16 ? "EXTINT" + n : "NMI", port, pin)) { Changed(n, sys.Port(port).Level(pin)); } } };
            sys.PinsChanged += () => { for(var n = 0; n <= 16; n++) { high[n] = sys.InputHigh(n < 16 ? "EXTINT" + n : "NMI"); Levels(n); } Update(); };
            sys.Woke += () => { for(var n = 0; n < 16; n++) { Levels(n); } Update(); };
        }

        public GPIO IRQ { get; private set; }

        public override void Reset()
        {
            on = false;
            nmi = evctrl = inten = flags = wakeup = config0 = config1 = nmiFlag = 0;
            Update();
        }

        private uint Sense(int n) { return n == 16 ? nmi & 0xF : (n < 8 ? config0 : config1) >> 4 * (n % 8) & 0xF; }

        private void Changed(int n, bool level)
        {
            if(level == high[n]) { return; }
            high[n] = level;
            var sense = Sense(n);
            if(on && ((sense & 7) >= 1 && (sense & 7) <= 3 || (sense & 8) != 0) && sys.Gclk(5, this) == 0)
            {
                if(sys.Down) { sys.Lacks(this, "text an edge came in STANDBY, but no clock runs to see it (GCLK_EIC; a level needs none)"); }
                return;
            }
            if(on && ((sense & 7) == 3 || (sense & 7) == (level ? 1 : 2))) { Happened(n); }
            if(on && n < 16 && (sense & 7) >= 4 && (evctrl >> n & 1) != 0) { sys.Line(0xC + n, level == ((sense & 7) == 4)); }      // the event is as long as the level
            Levels(n);
            Update();
        }

        private void Levels(int n)
        {
            var sense = Sense(n) & 7;
            if(on && (sense == 4 && high[n] || sense == 5 && !high[n]) && sys.HasPin(n < 16 ? "EXTINT" + n : "NMI")) { Happened(n); }
        }

        private void Happened(int n)
        {
            if(n == 16) { nmiFlag = 1; nvic.WriteDoubleWord(0xD04, 1u << 31); return; }
            flags |= 1u << n;
            if((evctrl >> n & 1) != 0 && (Sense(n) & 7) < 4) { sys.Happens(0xC + n); }
        }

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'A', 6)) { return 0; }
            switch(at)
            {
            case 0: return on ? 2u : 0;
            case 1: return pending ? 0x80u : 0;
            case 2: return nmi;
            case 3: return nmiFlag;
            case 4: return evctrl;
            case 8: case 0xC: return inten;
            case 0x10: return flags;
            case 0x14: return wakeup;
            case 0x18: return config0;
            default: return config1;
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'A', 6)) { return; }
            switch(at)
            {
            case 0:
                if((value & 1) != 0) { Reset(); return; }
                on = (value & 2) != 0;
                pending = on && (Enumerable.Range(0, 16).Any(n => { var s = Sense(n); return (s & 7) >= 1 && (s & 7) <= 3 || (s & 8) != 0; })) && sys.Gclk(5, this) == 0;       // ENABLE waits for the clock
                for(var n = 0; n <= 16; n++) { high[n] = sys.InputHigh(n < 16 ? "EXTINT" + n : "NMI"); Levels(n); }
                break;
            case 2: nmi = value & 0xF; break;
            case 3: nmiFlag &= ~value; Levels(16); break;
            case 4: evctrl = Merge(evctrl, value, mask) & 0x3FFFF; break;
            case 8: inten &= ~value; break;
            case 0xC: inten |= value & 0x3FFFF; break;
            case 0x10: flags &= ~value; for(var n = 0; n < 16; n++) { Levels(n); } break;
            case 0x14: wakeup = Merge(wakeup, value, mask) & 0x3FFFF; break;
            case 0x18: config0 = Merge(config0, value, mask); for(var n = 0; n < 8; n++) { Levels(n); } break;
            case 0x1C: config1 = Merge(config1, value, mask); for(var n = 8; n < 16; n++) { Levels(n); } break;
            }
            Update();
        }

        private void Update()
        {
            var tells = flags & inten;
            if(sys.Down && tells != 0 && (tells & wakeup) == 0) { sys.Lacks(this, "text an interrupt came in STANDBY, but its line is not in EIC_WAKEUP: the chip sleeps on"); return; }
            IRQ.Set(tells != 0);
        }

        private readonly SimoraSamSys sys;
        private readonly NVIC nvic;
        private readonly bool[] high = new bool[17];
        private uint nmi, nmiFlag, evctrl, inten, flags, wakeup, config0, config1;
        private bool on, pending;
    }

    // NVMCTRL: rows of four pages of 64 bytes. Firmware writes the page buffer at the page's own address, which Renode puts straight into the memory; what the flash really holds is
    // kept here, and a page counts only once it was written by command (or by itself: MANW 0). Bits go from 1 to 0 only. The rest is taken back and told.
    public class SimoraSamNvm : SimoraSamUnit
    {
        public SimoraSamNvm(IMachine machine, SimoraSamSys sys, MappedMemory flash, MappedMemory fuses)
        {
            this.machine = machine;
            this.sys = sys;
            this.flash = flash;
            this.fuses = fuses;
            sys.Nvm = this;
            IRQ = new GPIO();
            busy = new LimitTimer(machine.ClockSource, 1000000, this, "simora-samd21-nvm", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            busy.LimitReached += () => { busy.Enabled = false; Update(); };
            Registers = new SimoraSamRegs(Read, Write, 0, 2, 4, 4, 8, 4, 0xC, 1, 0x10, 1, 0x14, 1, 0x18, 2, 0x1C, 4, 0x20, 2);
            Clear();
        }

        public GPIO IRQ { get; private set; }
        public event Action<ulong, uint> Erased;              // address, bytes

        public override void Reset()
        {
            Settle();
            Clear();
        }

        public void Settle()                                  // what was in the page buffer only is not in the flash (a reset, a power cut)
        {
            if(real == null) { return; }
            var pages = Changed();
            foreach(var p in pages) { flash.WriteBytes(p * Page, real, p * Page, Page); }
            if(pages.Count > 0) { sys.Lacks(this, "text what was only in the page buffer is lost: no write command (WP) sent it to the flash"); }
            fuses.WriteBytes(0x4000, auxiliary, 0, Row);
        }

        public void Speed(double hz)                          // table 36-39: one wait state above 24 MHz at 2.7 V and more
        {
            if(hz > 24.1e6 && (ctrlb >> 1 & 0xF) == 0) { sys.Lacks(this, "text the flash needs a wait state at this clock (NVMCTRL CTRLB.RWS)"); }
        }

        private uint Read(int at)
        {
            Learn();
            switch(at)
            {
            case 0: return 0;
            case 4: return ctrlb;
            case 8: return (uint)(flash.Size / Page) | 3u << 16;
            case 0xC: case 0x10: return inten;
            case 0x14:
                if((ctrlb & 0x80) == 0 && !busy.Enabled) { ByItself(); }
                if(busy.Enabled) { sys.Pass(Math.Min(20, busy.Value)); return error ? 2u : 0; }
                return 1u | (error ? 2u : 0);
            case 0x18: return status | (Changed().Count > 0 ? 2u : 0);
            case 0x1C: return address;
            default: return locks;
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'B', 2)) { return; }
            Learn();
            switch(at)
            {
            case 0: Command(value); break;
            case 4: ctrlb = Merge(ctrlb, value, mask) & 0x7039E; Speed(sys.Hclk); break;
            case 0xC: inten &= ~value; break;
            case 0x10: inten |= value & 3; break;
            case 0x14: if((value & 2) != 0) { error = false; } break;
            case 0x18: status &= ~(value & 0x1C); break;
            case 0x1C: address = Merge(address, value, mask) & 0x3FFFFF; break;
            }
            Update();
        }

        private void Learn()
        {
            if(real != null) { return; }
            real = flash.ReadBytes(0, (int)flash.Size);
            auxiliary = fuses.ReadBytes(0x4000, Row);
        }

        private List<int> Changed()
        {
            var now = flash.ReadBytes(0, real.Length);
            var pages = new List<int>();
            for(var i = 0; i < real.Length; i += 8)
            {
                if(BitConverter.ToUInt64(now, i) != BitConverter.ToUInt64(real, i)) { pages.Add(i / Page); i = (i / Page + 1) * Page - 8; }
            }
            return pages;
        }

        private void Program(int page)
        {
            int before;
            writes.TryGetValue(page * Page / Row, out before);
            writes[page * Page / Row] = before + 1;
            if(before == 8) { sys.Lacks(this, string.Format("text the flash row at 0x{0:X} was written more than 8 times since it was erased, which the chip does not allow (data sheet 36.10)", page * Page / Row * Row)); }
            var now = flash.ReadBytes(page * Page, Page);
            for(var i = 0; i < Page; i++) { real[page * Page + i] &= now[i]; }
            flash.WriteBytes(page * Page, real, page * Page, Page);
        }

        private void ByItself()                               // MANW 0: the last word of a page starts its write
        {
            var pages = Changed();
            foreach(var p in pages) { Program(p); }
            if(pages.Count > 0) { Busy(2500 * pages.Count); }
        }

        private void Command(uint value)
        {
            if(value >> 8 != 0xA5 || busy.Enabled) { Fail(4); return; }
            var at = (int)(address * 2);
            var region = (int)Math.Min(15, at / Math.Max(1, flash.Size / 16));
            switch(value & 0x7F)
            {
            case 0x02:
                if(at >= flash.Size) { Fail(0x10); return; }
                if((locks >> region & 1) == 0) { Fail(8); return; }
                at -= at % Row;
                for(var i = 0; i < Row; i++) { real[at + i] = 0xFF; }
                writes.Remove(at / Row);
                flash.WriteBytes(at, real, at, Row);
                this.Log(LogLevel.Info, "flash erase 0x{0:X} 0x{1:X}", at, Row);
                if(Erased != null) { Erased((ulong)at, Row); }
                Busy(6000);
                return;
            case 0x04:
                var pages = Changed();
                if((locks >> region & 1) == 0) { Fail(8); return; }
                if(pages.Count > 0)
                {
                    Program(pages.Last());
                    Settle();                                 // the buffer holds one page
                }
                Busy(2500);
                return;
            case 0x05:
                fuses.WriteBytes(0x4000, Enumerable.Repeat((byte)0xFF, Row).ToArray(), 0, Row);
                auxiliary = fuses.ReadBytes(0x4000, Row);
                Busy(6000);
                return;
            case 0x06:
                var now = fuses.ReadBytes(0x4000, Row);
                for(var i = 0; i < Row; i++) { auxiliary[i] &= now[i]; }
                fuses.WriteBytes(0x4000, auxiliary, 0, Row);
                Busy(2500);
                return;
            case 0x40: locks &= ~(1u << region); return;
            case 0x41: locks |= 1u << region; return;
            case 0x42: status |= 1; return;
            case 0x43: status &= ~1u; return;
            case 0x44: foreach(var p in Changed()) { flash.WriteBytes(p * Page, real, p * Page, Page); } return;
            case 0x46: return;
            default: sys.Once(string.Format("NVMCTRL command 0x{0:X2} is not modelled", value & 0x7F)); return;
            }
        }

        private void Fail(uint bit)
        {
            status |= bit;
            error = true;
            this.Log(LogLevel.Warning, "Simora: the flash controller refuses a command (STATUS 0x{0:X})", status);
        }

        private void Busy(int us)
        {
            busy.Limit = (ulong)us;
            busy.ResetValue();
            busy.Enabled = true;
        }

        private void Update() { IRQ.Set((inten & ((busy.Enabled ? 0u : 1u) | (error ? 2u : 0))) != 0); }

        private void Clear()
        {
            busy.Reset();
            busy.EventEnabled = true;
            ctrlb = inten = status = address = 0;
            locks = sys.Fuse(1) >> 16;
            error = false;
            IRQ.Set(false);
        }

        private readonly Dictionary<int, int> writes = new Dictionary<int, int>();       // by row, since its erase
        private const int Page = 64, Row = 256;
        private readonly IMachine machine;
        private readonly SimoraSamSys sys;
        private readonly MappedMemory flash, fuses;
        private readonly LimitTimer busy;
        private byte[] real, auxiliary;
        private uint ctrlb, inten, status, address, locks;
        private bool error;
    }

    // DSU: who the chip is; its CRC and memory tests are a debugger's.
    public class SimoraSamDsu : SimoraSamUnit
    {
        public SimoraSamDsu(IMachine machine, uint did)
        {
            this.did = did;
            Registers = new SimoraSamRegs(at => at == 0x18 ? this.did : 0, (at, value, mask) => this.Log(LogLevel.Warning, "Simora: the DSU is not modelled"), 0, 1, 1, 1, 2, 1, 4, 4, 8, 4, 0xC, 4, 0x18, 4);
        }

        public override long Size { get { return 0x2000; } }
        public override void Reset() { }
        private readonly uint did;
    }

    // A unit that Simora does not have: it keeps what is written and says once that it is not modelled.
    public class SimoraSamMissing : SimoraSamUnit
    {
        public SimoraSamMissing(IMachine machine, SimoraSamSys sys, int bit = -1, string what = "")
        {
            this.machine = machine;
            this.sys = sys;
            this.bit = bit;
            this.what = what;
            Registers = new SimoraSamRegs(at => regs[at], Write).Many(0, 1, 0x400);
        }

        public override void Reset() { Array.Clear(regs, 0, regs.Length); }

        private void Write(int at, uint value, uint mask)
        {
            if(bit >= 0 && !sys.Clocked(this, 'C', bit)) { return; }
            regs[at] = value;
            if(value != 0) { sys.Once((what == "" ? machine.GetLocalName(this) : what) + " of the SAMD21 is not modelled"); }
        }

        private readonly IMachine machine;
        private readonly SimoraSamSys sys;
        private readonly int bit;
        private readonly string what;
        private readonly uint[] regs = new uint[0x400];
    }
}
