// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the first units of a Nuvoton NuMicro M031/M032 for Renode, which has no model of the family: SYS with CLK (write lock, clock
// tree, pin functions, resets), GPIO, UART, TIMER, WDT, I2C, SPI, ADC, PWM, BPWM. Written from the register descriptions of Nuvoton's M031 package (Apache-2.0;
// no code of it is here); reset values and formulas: M031/M032 Technical Reference Manual, Rev 2.02. simora/numicro.py makes the platform; renode.py loads this file with `include @Numicro.cs`.
//
// Strict, as the chip: a write to a protected register while SYS_REGLCTL is locked is ignored; a unit whose clock is off (APBCLK) reads 0
// and ignores writes; a UART reaches the outside only through pins whose function (GPx_MFP) is its TXD or RXD. What is missing is said
// once, as "chip setup: <unit> lacks <what>" (renode.py setup_faults). `Strict false` (lenient board): clock and pins are not asked.
// Oscillators and the PLL are stable at once. Not modelled: brown-out, NMI, HIRC trim, clock fail detection,
// IrDA and LIN, waking by an I2C address. Those that are asked for say so in the log.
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
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraNumicroSys : IDoubleWordPeripheral, IKnownSize
    {
        // pins: "UART0_TXD=B13:6,D3:9;UART0_RXD=..." every pin a signal can be on, with its number in GPx_MFP
        public SimoraNumicroSys(IMachine machine, NVIC nvic, string pins, ulong hxt = 32000000, bool pll = true, ulong maxHz = 48000000, bool hasLxt = true, uint pdid = 0)
        {
            this.machine = machine;
            this.nvic = nvic;
            IRQ = new GPIO();
            BOD = new GPIO();
            this.hxt = hxt;
            this.hasPll = pll;
            this.hasLxt = hasLxt;
            this.pdid = pdid;
            this.maxHz = maxHz;
            foreach(var entry in pins.Split(new[] { ';' }, StringSplitOptions.RemoveEmptyEntries))
            {
                var kv = entry.Split('=');
                signals[kv[0]] = kv[1].Split(',').Select(p => { var a = p.Split(':'); return Tuple.Create(a[0][0] - 'A', int.Parse(a[0].Substring(1)), uint.Parse(a[1])); }).ToArray();
            }
            resets = PowerOn;
            Clear();
        }

        public long Size { get { return 0x400; } }
        public bool Strict { get; set; } = true;
        public event Action ClocksChanged, PinsChanged, SupplyChanged;
        public event Action<uint> AdcTrigger, SyncStart;      // 1 a timer, 3 a PWM unit; PWM0, PWM1, BPWM0, BPWM1
        public void StartAdc(uint source) { if(AdcTrigger != null) { AdcTrigger(source); } }
        // The PDMA's requests, by their number in PDMA_REQSELn: a line that a unit holds, or a pulse. ByDma: the access that is going on is the PDMA's.
        public readonly Dictionary<int, Tuple<IPeripheral, Func<bool>>> Requests = new Dictionary<int, Tuple<IPeripheral, Func<bool>>>();
        public event Action<int> Asked;
        public bool ByDma;
        public Func<int, bool> Listens = source => false;          // whether a channel with work to do is waiting for this request
        public void Ask(int pulse = -1) { if(Asked != null) { Asked(pulse); } }
        public void Together(uint source) { if(SyncStart != null) { SyncStart(source); } }

        public void Attach()     // the platform is complete: a software reset (AIRCR) and the SysTick clock are seen at the NVIC
        {
            machine.SystemBus.SetHookBeforePeripheralWrite<uint>(nvic, (v, off) =>
            {
                if(off == 0xD0C && v >> 16 == 0x05FA && (v & 4) != 0) { resets |= SystemReset; }
                if(off == 0xD10)                                    // SCB SCR: Renode's SysTick would stop at SLEEPDEEP alone, so the bit stays here
                {
                    deepSleep = (v & 4) != 0;
                    return v & ~4u;
                }
                if(off == 0x10 && ((v & 4) != 0) != coreSysTick) { coreSysTick = (v & 4) != 0; SysTick(); }
                return v;
            });
            machine.SystemBus.SetHookAfterPeripheralRead<uint>(nvic, (v, off) => off == 0xD10 && deepSleep ? v | 4u : v);
            var cpu = machine.SystemBus.GetCPUs().OfType<Antmicro.Renode.Peripherals.CPU.TranslationCPU>().FirstOrDefault();
            if(cpu != null) { cpu.AddHookAtWfiStateChange(OnWfi); }
            machine.MachineReset += _ => Hold();
            Holds(this, () => (Bodctl & 0x11) == 0x11);
            Tell();
        }

        // Power-down (6.3.4): SLEEPDEEP, PDEN and WFI. HXT, HIRC, PLL, HCLK and the PCLKs stop, LXT and LIRC go on; a unit without a clock stands still.
        // A unit that wakes the chip calls Wake() before it raises its interrupt. Waking takes no time here (12 us on the chip, data sheet 8.3.4).
        public bool Down { get { return down; } }
        public bool Waiting { get { return waiting; } }       // the CPU is in WFI
        public GPIO IRQ { get; private set; }                 // PWRWU_INT
        public readonly SimoraNumicroTimer[] Timers = new SimoraNumicroTimer[4];
        public event Action<int, int> PinChanged;             // port, pin: a level from outside
        public void Outside(int port, int pin) { if(PinChanged != null) { PinChanged(port, pin); } }
        public void Holds(IPeripheral unit, Func<bool> flag) { wakeFlags.Add(Tuple.Create(unit, flag)); }     // a wake flag that has to be cleared before the next power-down

        public readonly List<Func<bool>> Blocks = new List<Func<bool>>();      // units that go on with a transfer: the CPU only waits

        // The supply (6.3.2.3, 6.3.2.4): below the brown-out detector's level it raises an interrupt, which wakes the chip, or holds it in reset; below the
        // LVR's level the chip is in reset. Levels are the data sheet's typical ones (table 8.5-1). Left out: respond time (16 and 120 us), de-glitch, hysteresis.
        public const double BandGap = 1.23;                 // typical (data sheet 8.4); AVDD is read from it
        public double Vdd { get { return vdd; } }
        public GPIO BOD { get; private set; }

        public void Supply(double volts)
        {
            vdd = volts;
            if(volts < 1.8) { this.Log(LogLevel.Warning, "Simora: VDD is {0} V, this chip is specified from 1.8 V", volts); }
            Brownout();
            if(held && !LowReset && !BodReset) { held = false; Hold(); }
            if(SupplyChanged != null) { SupplyChanged(); }
        }

        private uint Bodctl
        {
            get
            {
                if(!bodSet)                                 // from CONFIG0, at power-on and by most resets (table 6.3-1)
                {
                    bodSet = true;
                    var config = machine.SystemBus.ReadDoubleWord(0x300000);
                    regs[0x18 / 4] = 0x380 | (config >> 29 & 1) << 20 | (config >> 21 & 1) << 16 | (~config >> 20 & 1) << 3 | (~config >> 19 & 1);
                }
                return regs[0x18 / 4];
            }
        }

        private bool LowReset { get { return (Bodctl & 0x80) != 0 && vdd < ((Bodctl & 1u << 20) != 0 ? 1.7 : 1.6); } }
        private bool Low { get { return (Bodctl & 1) != 0 && vdd < ((Bodctl & 1u << 16) != 0 ? 2.5 : 2.0); } }
        private bool BodReset { get { return (Bodctl & 9) == 9 && Low; } }

        private void Brownout()
        {
            var low = Low;
            if(low != ((Bodctl & 0x40) != 0))
            {
                regs[0x18 / 4] ^= 0x40;
                if((Bodctl & 1) != 0) { regs[0x18 / 4] |= 0x10; }              // BODIF: VDD went through the level, down or up
                if((Bodctl & 9) == 1) { Wake(); }
            }
            BOD.Set((Bodctl & 0x19) == 0x11);
            if(held || !(LowReset || BodReset)) { return; }
            held = true;
            this.Log(LogLevel.Warning, "Simora: VDD is {0} V: the {1} holds the chip in reset", vdd, LowReset ? "low voltage reset" : "brown-out detector");
            Restart(LowReset ? LvrReset : BrownReset);
        }

        private void Hold()                                 // the CPU stands still while the supply keeps the chip in reset
        {
            foreach(var c in machine.SystemBus.GetCPUs().OfType<Antmicro.Renode.Peripherals.CPU.TranslationCPU>()) { if(c.IsHalted != held) { c.IsHalted = held; } }
        }

        public void Wake()
        {
            if(!down) { return; }
            down = false;
            regs[0x200 / 4] = (regs[0x200 / 4] & ~0x80u) | ((regs[0x200 / 4] & 0x20) != 0 ? 0x40u : 0);
            Tell();
            IRQ.Set((regs[0x200 / 4] & 0x60) == 0x60);
        }

        private void OnWfi(bool inWfi)
        {
            waiting = inWfi;
            if(!inWfi) { Wake(); return; }
            var pden = (regs[0x200 / 4] & 0x80) != 0;
            if(!pden && !deepSleep) { return; }
            if(pden != deepSleep)
            {
                if(!said.Contains(machine.GetLocalName(this) + "unlock CLK_PWRCTL")) { Lacks(this, pden ? "SLEEPDEEP" : "PDEN"); }   // else the reason has been told
                return;
            }
            if(Blocks.Any(b => b())) { return; }                    // PDBOPT of a USCI: idle until its word is through
            var held = wakeFlags.Where(f => f.Item2()).ToArray();
            foreach(var f in held) { Lacks(f.Item1, "a cleared wake flag"); }
            if(held.Length > 0) { return; }
            down = true;
            Tell();
        }

        public void Reset()
        {
            waiting = false;
            var bod = bodSet && (cause & (BrownReset | CpuReset)) != 0 ? regs[0x18 / 4] : 0;       // these two keep BODEN, BODVL and BODRSTEN
            cause = 0;
            Clear();
            bodSet = bod != 0;
            regs[0x18 / 4] = bod;
            Tell();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x000: return pdid;
            case 0x004: return resets;
            case 0x018: return Bodctl;
            case 0x100: return open ? 1u : 0u;
            case 0x250: return Status();
            case 0x3FC: return down ? 1u : 0u;                      // not on the chip: for PowerTime.cs
            default: return regs[offset / 4];
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var i = offset / 4;
            uint locked;
            if(offset == 0x018 && !bodSet) { var load = Bodctl; }
            if(offset == 0x100)
            {
                key = value == 0x59 ? 1 : value == 0x16 && key == 1 ? 2 : value == 0x88 && key == 2 ? 3 : 0;
                open = key == 3;
                return;
            }
            if(!open && Protected.TryGetValue(offset, out locked) && ((regs[i] ^ value) & locked) != 0)
            {
                this.Log(LogLevel.Error, "Simora: write of 0x{0:X8} to the protected register 0x{1:X8} while SYS_REGLCTL is locked: ignored", value, 0x40000000 + offset);
                Lacks(this, "unlock " + Name(offset));
                value = (value & ~locked) | (regs[i] & locked);
            }
            switch(offset)
            {
            case 0x000: case 0x250: case 0x3FC: return;             // PDID, STATUS
            case 0x004: resets &= ~value; return;
            case 0x018:
                regs[i] = (value & 0x1177A9) | (regs[i] & 0x40) | (regs[i] & ~value & 0x10);
                Brownout();
                return;
            case 0x008:
                if((value & 1) != 0) { Restart(PowerOnFlag); }      // CHIPRST
                else if((value & 2) != 0) { Restart(CpuReset); }    // CPURST: here the whole chip restarts
                else if(AhbReset != null) { AhbReset(value); }
                return;
            case 0x00C: case 0x010:                                 // IPRST1, IPRST2
                regs[i] = value;
                foreach(var u in units.Where(u => u.Key / 32 == (offset - 0xC) / 4 && (value >> u.Key % 32 & 1) != 0).SelectMany(u => u.Value).ToArray()) { u(); }
                return;
            }
            var was = regs[i];
            regs[i] = value;
            if(offset == 0x200)                                     // PDWKIF is written 1 to clear
            {
                regs[i] = value = (value & ~0x40u) | (was & ~value & 0x40);
                IRQ.Set((value & 0x60) == 0x60);
            }
            if(offset >= 0x30 && offset < 0x70 && was != value)
            {
                var port = ports[(offset - 0x30) / 8];
                if(port != null) { port.Refresh(0xFFFF, true); }
                if(PinsChanged != null) { PinsChanged(); }
            }
            if(offset >= 0x200 && offset < 0x250 && was != value)
            {
                if(Hclk() == 0)
                {
                    this.Log(LogLevel.Error, "Simora: HCLK has no clock (CLKSEL0 0x{0:X}, PWRCTL 0x{1:X}): the change is not taken", regs[0x210 / 4], regs[0x200 / 4]);
                    regs[i] = was;
                    switchFailed = offset == 0x210;
                    return;
                }
                if(offset == 0x210) { switchFailed = false; }
                Tell();
            }
        }

        public void Add(int bit, Action reset)      // a unit: its bit in APBCLK0 (0 to 31) or APBCLK1 (32 to 63), the same as in IPRST1 and IPRST2
        {
            List<Action> l;
            if(!units.TryGetValue(bit, out l)) { units[bit] = l = new List<Action>(); }
            l.Add(reset);
        }

        public void AddPort(int port, SimoraNumicroGpio gpio) { ports[port] = gpio; }

        public bool Clocked(IPeripheral unit, int bit)
        {
            if(!Strict || (regs[0x208 / 4 + bit / 32] >> bit % 32 & 1) != 0) { return true; }
            Lacks(unit, "clock");
            return false;
        }

        public event Action<uint> AhbReset;       // SYS_IPRST0: the units on the AHB 
        public bool AhbClocked(IPeripheral unit, int bit)
        {
            if(!Strict || (regs[0x204 / 4] >> bit & 1) != 0) { return true; }
            Lacks(unit, "clock");
            return false;
        }

        public bool HasPin(string signal)
        {
            return !Strict || Where(signal) != null;
        }

        private readonly List<int[]> pinWires = new List<int[]>();
        public bool Wired(string from, string to) { return pinWires.Any(w => Carries(from, w[0], w[1]) && Carries(to, w[2], w[3])); }
        public void WirePins(int fromPort, int fromPin, int toPort, int toPin) { pinWires.Add(new[] { fromPort, fromPin, toPort, toPin }); ports[fromPort].Connections[fromPin].Connect(ports[toPort], toPin); }     // a wire between two pins (board key pin_wires)

        public double? WiredLevel(int port, int pin)     // the voltage that an output puts on a wire to this pin
        {
            var w = pinWires.FirstOrDefault(x => x[2] == port && x[3] == pin);
            return w == null ? (double?)null : OutputHigh(w[0], w[1]) ? vdd : 0;
        }

        public bool Heard(string signal)            // whether anything is connected to a pin that carries it
        {
            return On(signal).Any(p => ports[p.Item1] != null && ports[p.Item1].Connections[p.Item2].IsConnected);
        }

        public bool Level(int port, int pin) { return ports[port] != null && ports[port].Line(pin); }
        public bool InputHigh(string signal) { return On(signal).Any(p => Level(p.Item1, p.Item2)); }
        public bool OutputHigh(int port, int pin) { return ports[port] != null && ports[port].Connections[pin].IsSet; }
        public void WatchOutput(int port, int pin, Action<bool> changed) { ((GPIO)ports[port].Connections[pin]).AddStateChangedHook(changed); }

        public void Sync()                          // the CPU's instructions into the machine's time
        {
            var cpu = machine.SystemBus.GetCPUs().OfType<Antmicro.Renode.Peripherals.CPU.TranslationCPU>().FirstOrDefault();
            if(cpu != null && cpu.OnPossessedThread) { cpu.SyncTime(); }
        }

        public bool Carries(string signal, int port, int pin) { return On(signal).Any(p => p.Item1 == port && p.Item2 == pin); }

        public bool Unset(string signal, int port, int pin)      // a pin that could carry it, but none has been told to
        {
            Tuple<int, int, uint>[] all;
            return !On(signal).Any() && signals.TryGetValue(signal, out all) && all.Any(p => p.Item1 == port && p.Item2 == pin);
        }

        public bool IsI2c(int port, int pin)
        {
            var function = Function(port, pin);
            return function != 0 && signals.Any(s => ((s.Key.StartsWith("I2C", StringComparison.Ordinal) && (s.Key.EndsWith("SDA", StringComparison.Ordinal) || s.Key.EndsWith("SCL", StringComparison.Ordinal)))
                                                      || onI2c.Any(u => s.Key == u + "_DAT0" || s.Key == u + "_CLK"))
                                                     && s.Value.Any(p => p.Item1 == port && p.Item2 == pin && p.Item3 == function));
        }

        public void OnI2c(string usci, bool yes) { if(yes) { onI2c.Add(usci); } else { onI2c.Remove(usci); } }       // a USCI whose pins are SDA and SCL now

        public void Lacks(IPeripheral unit, string what)
        {
            var name = machine.GetLocalName(unit);
            if(said.Add(name + what)) { this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", name, what); }
        }

        public void Drive(string signal, bool level)     // a unit's output, to the pins that carry it
        {
            foreach(var p in On(signal)) { if(ports[p.Item1] != null) { ports[p.Item1].Carry(p.Item2, level); } }
        }

        public uint Function(int port, int pin) { return regs[(0x30 + port * 8 + pin / 8 * 4) / 4] >> pin % 8 * 4 & 0xF; }

        public int Eint(int port, int pin)     // 0 to 5 when the pin is an external interrupt, else -1
        {
            for(var n = 0; n < 6; n++) { if(On("INT" + n).Any(p => p.Item1 == port && p.Item2 == pin)) { return n; } }
            return -1;
        }

        public void Restart(uint flag)
        {
            resets |= flag;
            cause = flag;
            machine.RequestReset();
        }

        public bool Open { get { return open; } }
        public uint Reg(long offset) { return regs[offset / 4]; }
        public ulong Hxt { get { return !down && (regs[0x200 / 4] & 1) != 0 ? hxt : 0; } }
        public ulong Lxt { get { return hasLxt && (regs[0x200 / 4] & 2) != 0 ? 32768UL : 0; } }
        public ulong Hirc { get { return !down && (regs[0x200 / 4] & 4) != 0 ? 48000000UL : 0; } }
        public ulong Lirc { get { return (regs[0x200 / 4] & 8) != 0 ? 38400UL : 0; } }

        public ulong Pll()
        {
            var c = regs[0x240 / 4];
            if(!hasPll) { return Hirc; }
            if((c & 0x50000) != 0) { return 0; }                       // PD, OE
            var fin = (c & 0x80000) != 0 ? Hirc / 4 : Hxt;
            return (c & 0x20000) != 0 ? fin : fin * ((c & 0x1FF) + 2) / ((c >> 9 & 0x1F) + 2) / new ulong[] { 1, 2, 2, 4 }[c >> 14 & 3];
        }

        public ulong Hclk()
        {
            ulong hz;
            if(down) { return 0; }
            switch(regs[0x210 / 4] & 7)
            {
            case 0: hz = Hxt; break;
            case 1: hz = Lxt; break;
            case 2: hz = Pll(); break;
            case 3: hz = Lirc; break;
            case 7: hz = Hirc; break;
            default: hz = 0; break;
            }
            return hz / ((regs[0x220 / 4] & 0xF) + 1);
        }

        public ulong Pclk(int n) { return Hclk() >> (int)Math.Min(4, regs[0x234 / 4] >> 4 * n & 7); }

        public string Report()                      // the clocks of a chip that is awake
        {
            var was = down;
            down = false;
            var text = string.Format("{0} {1} {2} {3} {4}", Hclk(), Pclk(0), Pclk(1), Crystal() ? 1 : 0, hxt);
            down = was;
            return text;
        }

        private static string Name(long offset)
        {
            switch(offset)
            {
            case 0x008: return "SYS_IPRST0";
            case 0x018: return "SYS_BODCTL";
            case 0x200: return "CLK_PWRCTL";
            case 0x208: return "CLK_APBCLK0";
            case 0x210: return "CLK_CLKSEL0";
            case 0x214: return "CLK_CLKSEL1";
            case 0x240: return "CLK_PLLCTL";
            default: return string.Format("0x{0:X}", 0x40000000 + offset);
            }
        }

        private bool Crystal()
        {
            var sel = regs[0x210 / 4] & 7;
            return sel == 0 || (sel == 2 && hasPll && (regs[0x240 / 4] & 0x80000) == 0);
        }

        private Tuple<int, int, uint> Where(string signal) { return On(signal).FirstOrDefault(); }

        private IEnumerable<Tuple<int, int, uint>> On(string signal)
        {
            Tuple<int, int, uint>[] all;
            return signals.TryGetValue(signal, out all) ? all.Where(p => Function(p.Item1, p.Item2) == p.Item3) : Enumerable.Empty<Tuple<int, int, uint>>();
        }

        private uint Status()
        {
            return (Hxt != 0 ? 1u : 0) | (Lxt != 0 ? 2u : 0) | (hasPll && Pll() != 0 ? 4u : 0) | (Lirc != 0 ? 8u : 0) | (Hirc != 0 ? 0x10u : 0) | (switchFailed ? 0x80u : 0);
        }

        private void Tell()
        {
            if(Hclk() > maxHz) { this.Log(LogLevel.Error, "Simora: HCLK is {0} Hz, this chip is specified up to {1} Hz", Hclk(), maxHz); }
            SysTick();
            Speed();
            var handler = ClocksChanged;
            if(handler != null) { handler(); }
        }

        public void Speed()     // the instruction rate (PowerTime.cs)
        {
            IPeripheral speed;
            if(!down && Hclk() != 0 && machine.TryGetByName("sysbus.powerTime", out speed)) { speed.GetType().GetMethod("Clock").Invoke(speed, new object[] { Hclk() }); }
        }

        private void SysTick()
        {
            var hclk = Hclk();
            if(!coreSysTick)
            {
                switch(regs[0x210 / 4] >> 3 & 7)
                {
                case 0: hclk = Hxt; break;
                case 1: hclk = Lxt; break;
                case 2: hclk = Hxt / 2; break;
                case 3: hclk = Hclk() / 2; break;
                default: hclk = Hirc / 2; break;
                }
            }
            if(down) { hclk = 1; }                       // as good as stopped
            if(hclk != 0) { nvic.Frequency = hclk; }
        }

        private void Clear()
        {
            var lxt = regs[0x200 / 4] & 0x7000002;      // kept by every reset but power-on, with the watchdog's clock source (Table 6.3-1)
            var wdt = first ? 3 : regs[0x214 / 4] & 3;
            first = false;
            Array.Clear(regs, 0, regs.Length);
            regs[0x200 / 4] = 0x0231001C | lxt;         // PWRCTL: HIRC and LIRC on
            regs[0x204 / 4] = 0x4;             // AHBCLK: the flash controller
            regs[0x208 / 4] = 1;               // APBCLK0: the watchdog
            regs[0x210 / 4] = 0x3F;            // CLKSEL0: HIRC (CONFIG0 erased)
            regs[0x214 / 4] = 0x44777738 | wdt;      // CLKSEL1
            regs[0x218 / 4] = 0x20032B;        // CLKSEL2
            regs[0x21C / 4] = 0x44444400;      // CLKSEL3
            regs[0x240 / 4] = 0x5C25E;         // PLLCTL: powered down
            regs[0x58 / 4] = 0xEE;             // GPF_MFPL: PF0 and PF1 are the debugger's
            open = switchFailed = down = deepSleep = false;
            IRQ.Set(false);
            BOD.Set(false);
            coreSysTick = true;
            key = 0;
        }

        private const uint PowerOnFlag = 1, PowerOn = 0x43, SystemReset = 0x20, CpuReset = 0x80;
        public const uint WatchdogReset = 4, LvrReset = 8, BrownReset = 0x10;

        private static readonly Dictionary<long, uint> Protected = new Dictionary<long, uint>
        {
            { 0x008, 0xFFFFFFFF }, { 0x018, 0x1177A9 }, { 0x024, 0xFFFFFFFF }, { 0x078, 0xFFFFFFFF }, { 0x1EC, 0xFFFFFFFF },
            { 0x200, 0x067020BF }, { 0x208, 1 }, { 0x210, 0x13F }, { 0x214, 0xF }, { 0x240, 0xFFFFFFFF }, { 0x280, 0xFFFFFFFF },
        };

        private readonly IMachine machine;
        private readonly NVIC nvic;
        private readonly ulong hxt, maxHz;
        private readonly bool hasPll, hasLxt;
        private readonly uint pdid;
        private readonly uint[] regs = new uint[0x100];
        private readonly Dictionary<string, Tuple<int, int, uint>[]> signals = new Dictionary<string, Tuple<int, int, uint>[]>();
        private readonly Dictionary<int, List<Action>> units = new Dictionary<int, List<Action>>();
        private readonly SimoraNumicroGpio[] ports = new SimoraNumicroGpio[8];
        private readonly HashSet<string> said = new HashSet<string>();
        private readonly HashSet<string> onI2c = new HashSet<string>();
        private uint resets, cause;
        private double vdd = 3.3;
        private int key;
        private readonly List<Tuple<IPeripheral, Func<bool>>> wakeFlags = new List<Tuple<IPeripheral, Func<bool>>>();
        private bool open, switchFailed, coreSysTick, bodSet, held, down, waiting, deepSleep, first = true;
    }

    // A port. Modes: input, push-pull, open drain, quasi-bidirectional. The connections carry what the pin puts on the line (DOUT, or the unit
    // that has the pin); OnGPIO is the outside. An open-drain or quasi-bidirectional pin that nothing outside drives reads what DOUT says
    // (its pull-up; for open drain the board's), and so does a line of I2C: high.
    public class SimoraNumicroGpio : IDoubleWordPeripheral, IKnownSize, INumberedGPIOOutput, IGPIOReceiver
    {
        public SimoraNumicroGpio(IMachine machine, SimoraNumicroSys sys, int port)
        {
            this.machine = machine;
            this.sys = sys;
            this.port = port;
            Connections = Enumerable.Range(0, 16).ToDictionary(n => n, n => (IGPIO)new GPIO());
            IRQ = new GPIO();
            EINT024 = new GPIO();
            EINT135 = new GPIO();
            sys.AddPort(port, this);
            Clear();
        }

        public long Size { get { return 0x40; } }
        public IReadOnlyDictionary<int, IGPIO> Connections { get; private set; }
        public GPIO IRQ { get; private set; }
        public GPIO EINT024 { get; private set; }
        public GPIO EINT135 { get; private set; }

        public void Reset() { Clear(); Refresh(0xFFFF, false); }     // the levels from outside stay

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return mode;
            case 0x04: return dinoff;
            case 0x08: return dout;
            case 0x0C: return mask;
            case 0x10: return (uint)Enumerable.Range(0, 16).Sum(n => Line(n) ? 1 << n : 0);
            case 0x14: return dben;
            case 0x18: return type;
            case 0x1C: return inten;
            case 0x20: return src;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x00: mode = value; break;
            case 0x04: dinoff = value & 0xFFFF0000; break;
            case 0x08: dout = ((dout & mask) | (value & ~mask)) & 0xFFFF; break;
            case 0x0C: mask = value & 0xFFFF; return;
            case 0x14: dben = value & 0xFFFF; return;
            case 0x18: type = value & 0xFFFF; break;
            case 0x1C: inten = value; break;
            case 0x20: src &= ~value; break;
            default: return;
            }
            Refresh(0xFFFF, true);
        }

        public void OnGPIO(int number, bool value)
        {
            if(number < 0 || number > 15) { return; }
            var other = ((outside >> number & 1) != 0) != value;
            known |= 1u << number;
            outside = value ? outside | 1u << number : outside & ~(1u << number);
            Refresh(1u << number, true);
            if(other) { sys.Outside(port, number); }
        }

        public bool Line(int n)       // as the firmware reads it
        {
            if((dinoff >> 16 + n & 1) != 0) { return false; }
            var ext = (outside >> n & 1) != 0;
            var set = (known >> n & 1) != 0;
            switch(sys.Function(port, n) == 0 ? mode >> 2 * n & 3 : 0)
            {
            case 0: return ext || (!set && sys.IsI2c(port, n));
            case 1: return (dout >> n & 1) != 0;
            default: return (dout >> n & 1) != 0 && (!set || ext);
            }
        }

        public void SetOut(int n, bool level)
        {
            dout = level ? dout | 1u << n : dout & ~(1u << n);
            Refresh(1u << n, true);
        }

        public void Carry(int n, bool level) { Connections[n].Set(level); }

        public uint Debounce { get; set; }      // GPIO_DBCTL, one for all ports

        public void Refresh(uint which, bool edges)
        {
            for(var n = 0; n < 16; n++)
            {
                if((which >> n & 1) == 0) { continue; }
                if(sys.Function(port, n) == 0)
                {
                    var on = (mode >> 2 * n & 3) != 0;
                    if(on || (driven >> n & 1) != 0) { Connections[n].Set(on && (dout >> n & 1) != 0); }     // an input that was never an output says nothing to the parts
                    driven = on ? driven | 1u << n : driven & ~(1u << n);
                }
                var level = Line(n);
                if(level != ((last >> n & 1) == 1) || !edges)
                {
                    last = level ? last | 1u << n : last & ~(1u << n);
                    if(edges && (type >> n & 1) == 0) { Changed(n, level); }
                    else { steady = level ? steady | 1u << n : steady & ~(1u << n); }
                }
                if((type >> n & 1) != 0 && (inten >> (level ? n + 16 : n) & 1) != 0) { src |= 1u << n; }
            }
            Tell();
        }

        private void Changed(int n, bool level)
        {
            if((dben >> n & 1) == 0 || (sys.Down && (Debounce & 0x10) == 0)) { Edge(n, level); return; }     // Table 6.5-1: no de-bounce by HCLK in power-down
            var hz = (Debounce & 0x10) != 0 ? sys.Lirc : sys.Hclk();
            if(hz == 0) { this.Log(LogLevel.Error, "Simora: the de-bounce clock (GPIO_DBCTL DBCLKSRC) is off: no interrupt from pin {0}", n); return; }
            var turn = ++turns[n];
            var us = 2e6 * (1UL << (int)(Debounce & 0xF)) / hz;            // the level must stay for two samples
            machine.ScheduleAction(TimeInterval.FromMicroseconds((ulong)Math.Max(1, us)), _ => { if(turn == turns[n]) { Edge(n, level); Tell(); } });
        }

        private void Edge(int n, bool level)
        {
            if(((steady >> n & 1) != 0) == level) { return; }
            steady = level ? steady | 1u << n : steady & ~(1u << n);
            if((inten >> (level ? n + 16 : n) & 1) != 0) { src |= 1u << n; }
        }

        private void Tell()
        {
            bool plain = false, even = false, odd = false;
            for(var n = 0; n < 16 && src != 0; n++)
            {
                if((src >> n & 1) == 0) { continue; }
                var e = sys.Eint(port, n);
                if(e < 0) { plain = true; } else if(e % 2 == 0) { even = true; } else { odd = true; }
            }
            if(plain || even || odd) { sys.Wake(); }
            IRQ.Set(plain);
            EINT024.Set(even);
            EINT135.Set(odd);
        }

        private void Clear()
        {
            mode = dinoff = mask = dben = type = inten = src = 0;       // CIOINI of an erased CONFIG0: inputs
            dout = new[] { 0xFFFFu, 0xFFFFu, 0x7FFFu, 0xFFFFu, 0xFFFFu, 0xCFFFu, 0xFE1Cu, 0x0FF0u }[port];
            Debounce = 0x20;
        }

        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly int port;
        private readonly int[] turns = new int[16];
        private uint mode, dinoff, dout, mask, dben, type, inten, src, outside, known, last, steady, driven;
    }

    // GPIO_DBCTL (0x40004440) and the word per pin at 0x40004800 (PA0 and so on in the package's gpio.h)
    public class SimoraNumicroPins : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroPins(IMachine machine, SimoraNumicroGpio a, SimoraNumicroGpio b, SimoraNumicroGpio c, SimoraNumicroGpio d,
                                 SimoraNumicroGpio e, SimoraNumicroGpio f, SimoraNumicroGpio g, SimoraNumicroGpio h)
        {
            ports = new[] { a, b, c, d, e, f, g, h };
        }

        public long Size { get { return 0x5C0; } }
        public void Reset() { }

        public uint ReadDoubleWord(long offset)
        {
            var n = (int)(offset - 0x3C0) / 4;
            return offset == 0 ? ports[0].Debounce : n >= 0 ? (ports[n / 16].Line(n % 16) ? 1u : 0u) : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var n = (int)(offset - 0x3C0) / 4;
            if(offset == 0) { foreach(var p in ports) { p.Debounce = value & 0x3F; } }
            else if(offset >= 0x3C0) { ports[n / 16].SetOut(n % 16, (value & 1) != 0); }
        }

        private readonly SimoraNumicroGpio[] ports;
    }

    // UART0 to UART7: 16 bytes of FIFO each way, every byte takes its time on the wire at the rate that BAUD and the unit's clock give. RS-485 (AUD, NMM, AAD), flow control by
    // nRTS and nCTS, auto-baud and one wire. What comes over Put() or from a joined UART has its own bit time and parity bit and is sampled bit by bit; what the console or a
    // service sends has the receiver's rate and no parity error.
    public class SimoraNumicroUart : UARTBase, IDoubleWordPeripheral, IKnownSize, ISimoraNumicroLine
    {
        public SimoraNumicroUart(IMachine machine, SimoraNumicroSys sys, int number) : base(machine)
        {
            this.machine = machine;
            this.sys = sys;
            this.number = number;
            IRQ = new GPIO();
            tx = Clock(machine, "simora-numicro-tx", Sent);
            rx = Clock(machine, "simora-numicro-rx", Arrived);
            quiet = Clock(machine, "simora-numicro-rxto", () => { quiet.Enabled = false; if(fifo.Count > 0) { timeout = true; if(sys.Down && (Waker & 0x14) == 0x14) { Wakes(0x10); } Update(); } });
            sys.Add(16 + number, Clear);
            sys.Holds(this, () => woke != 0);
            sys.ClocksChanged += () => { Next(); Update(); };
            sys.PinsChanged += () => { if(peer == null) { ctsHigh = sys.InputHigh(Name + "_nCTS"); } rtsTold = false; Rts(); };
            sys.PinChanged += (port, pin) => { if(sys.Carries(Name + "_nCTS", port, pin)) { Cts(sys.Level(port, pin)); } };
            request = new[] { 4, 6, 8, 36, 38, 40, 42, 44 }[number];
            sys.Requests[request] = Tuple.Create<IPeripheral, Func<bool>>(this, () => (inten & 0x4000) != 0 && send.Count < 16 && !Held);
            sys.Requests[request + 1] = Tuple.Create<IPeripheral, Func<bool>>(this, () => (inten & 0x8000) != 0 && fifo.Count > 0 && !Held);
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public override Bits StopBits { get { return (line & 4) != 0 ? Bits.Two : Bits.One; } }
        public override Parity ParityBit { get { return (line & 8) == 0 ? Parity.None : (line & 0x10) != 0 ? Parity.Even : Parity.Odd; } }
        public override uint BaudRate { get { return (uint)Math.Round(Rate()); } }

        public override void Reset()
        {
            base.Reset();
            wire.Clear();
            Clear();
        }

        // --- what is around the unit (renode.py) ---

        public void Put(uint value, double rate, int ninth) { Take(new SimoraNumicroFrame { Value = value & 0xFF, Rate = rate, Ninth = ninth }); }     // ninth: the bit after the data, -1 none

        public ISimoraNumicroLine Peer { set { peer = value; } }
        public void Join(ISimoraNumicroLine other) { peer = other; other.Peer = this; }     // TXD to RXD and nRTS to nCTS, both ways; one wire when both are in that mode
        public string CtsSignal { get { return Name + "_nCTS"; } }

        public void OtherRate(double hz) { far = new SimoraOtherSide(machine, this, hz); }       // the baud rate of the service on the line

        public void Transceiver(int port, int pin)       // an RS-485 transceiver: its DE and /RE are on this pin
        {
            de = Tuple.Create(port, pin);
            sys.WatchOutput(port, pin, high =>
            {
                sys.Sync();
                if(!high && sending && !gap && !silent && cut < 0) { cut = (tx.Limit - tx.Value) / (double)tx.Limit * bits; }
                if(high && rx.Enabled) { talkedOver = true; }
            });
        }

        // --- registers ---

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 16 + number)) { return 0; }
            switch(offset)
            {
            case 0x00:
                timeout = false;
                var value = fifo.Count > 0 ? fifo.Dequeue() : 0u;
                Update();
                return value;
            case 0x04: return inten;
            case 0x08: return control;
            case 0x0C: return line;
            case 0x10: return modem | (RtsHigh() ? 1u << 13 : 0);
            case 0x14: return ctsActive | (ctsHigh ? 0x10u : 0) | (ctsChanged ? 1u : 0);
            case 0x18:
                return errors | (uint)(fifo.Count & 15) << 8 | (fifo.Count == 0 ? 1u << 14 : 0) | (fifo.Count == 16 ? 1u << 15 : 0) | (uint)(send.Count & 15) << 16
                     | (send.Count == 0 ? 1u << 22 : 0) | (send.Count == 16 ? 1u << 23 : 0) | (send.Count == 0 && !Busy ? 1u << 28 : 0) | (rx.Enabled ? 0 : 1u << 29)
                     | ((select & 8) != 0 && !Busy && !rx.Enabled ? 0 : 1u << 31);
            case 0x1C: var f = Flags(); return f | (f & inten & 0x7F) << 8 | (f & inten & 0x410000) << 8 | ((inten & 0xC000) != 0 ? (f & 0x3C) << 16 | (f & inten & 0x3C) << 24 : 0) | ((errors & 6) != 0 && (inten & 1u << 18) != 0 ? 1u << 31 : 0);
            case 0x20: return toic;
            case 0x24: return baud;
            case 0x2C: return altctl | ((errors & 6) != 0 ? 1u << 17 : 0);
            case 0x30: return select;
            case 0x44: return woke;
            default: return other[(offset & 0x7F) / 4];
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 16 + number)) { return; }
            switch(offset)
            {
            case 0x00:
                if(send.Count >= 16) { errors |= 1u << 24; Update(); return; }
                send.Enqueue(value & 0x1FF);
                Next();
                break;
            case 0x04:
                inten = value;
                Next();
                break;
            case 0x08:
                control = value & 0xF01F1;
                if((value & 2) != 0) { fifo.Clear(); timeout = false; quiet.Enabled = false; }
                if((value & 4) != 0) { send.Clear(); tx.Enabled = sending = gap = false; }
                break;
            case 0x0C: line = value & 0x3FF; break;
            case 0x10: modem = value & 0x202; break;
            case 0x14:
                ctsActive = value & 0x100;
                if((value & 1) != 0) { ctsChanged = false; }
                Next();
                break;
            case 0x18: errors &= ~value; break;
            case 0x1C: conflict = conflict && (value & 0x10000) == 0; break;
            case 0x20: toic = value & 0xFFFF; break;
            case 0x24: baud = value; break;
            case 0x2C:
                altctl = value & 0xFF1C87CF;
                if((value & 0xC0) != 0) { this.Log(LogLevel.Warning, "Simora: LIN breaks (UART_ALTCTL 0x{0:X}) are not modelled", value); }
                if((value & 0x300) == 0x300) { this.Log(LogLevel.Error, "Simora: RS485NMM and RS485AAD together are not allowed"); }
                listening = false;
                break;
            case 0x30:
                select = value & 0xF;
                if((value & 7) != 0 && (value & 7) != Rs485 && (value & 7) != OneWire) { this.Log(LogLevel.Warning, "Simora: UART_FUNCSEL {0} (LIN, IrDA) is not modelled: plain UART", value & 7); }
                Next();
                break;
            case 0x44: woke &= ~value; break;
            default: other[(offset & 0x7F) / 4] = value; break;
            }
            Update();
        }

        // --- receiving ---

        protected override void CharWritten()      // a byte of the console or a service: at the receiver's own rate
        {
            byte value;
            while(TryGetCharacter(out value)) { wire.Enqueue(new SimoraNumicroFrame { Value = value, Ninth = far != null && (line & 8) != 0 ? (int)ParityOf(value) : -1, Rate = far == null ? 0 : far.Rate, Answer = de != null }); }
            if(!rx.Enabled) { Hear(); }
        }

        protected override void QueueEmptied()
        {
        }

        public void Take(SimoraNumicroFrame frame)
        {
            wire.Enqueue(frame);
            if(!rx.Enabled) { Hear(); }
        }

        private void Hear()                        // the next byte's start bit
        {
            var now = machine.ElapsedVirtualTime.TimeElapsed;
            if(wire.Peek().Answer && now < answerFrom)     // who answers on RS-485 leaves 3.5 characters of silence (Modbus over Serial Line V1.02, 2.5.1.1)
            {
                if(!pausing)
                {
                    pausing = true;
                    machine.ScheduleAction(answerFrom - now, _ => { pausing = false; if(!rx.Enabled && wire.Count > 0) { Hear(); } });
                }
                return;
            }
            if(sys.Down && Rate() < 1)             // no clock: the start bit can wake the chip, and the byte is caught when DWKCOMP says how late the clock was
            {
                if(!sys.HasPin(Name + "_RXD") || (Waker & 2) == 0)
                {
                    sys.Lacks(this, "ears while the chip sleeps");
                    wire.Clear();
                    return;
                }
                Wakes(2);
                var comp = other[0x48 / 4] & 0xFFFF;
                if(comp == 0 || comp >= (baud & 0xFFFF))
                {
                    sys.Lacks(this, "DWKCOMP");
                    wire.Dequeue();
                    if(wire.Count == 0) { return; }
                }
            }
            talkedOver = de != null && sys.OutputHigh(de.Item1, de.Item2);
            if((select & 7) == OneWire && sending && !gap) { conflict = true; Update(); }
            var frame = wire.Peek();
            Run(rx, frame.Rate > 0 ? frame.Length : FrameBits(), frame.Rate);
        }

        private void Arrived()
        {
            rx.Enabled = false;
            if(wire.Count == 0) { return; }
            var frame = wire.Dequeue();
            var over = talkedOver;
            var deaf = sys.Down && Rate() < 1;     // the clock stopped in the middle of it
            if(wire.Count > 0) { Hear(); }
            if(deaf) { sys.Lacks(this, "ears while the chip sleeps"); return; }
            if((select & 8) != 0 || !sys.Clocked(this, 16 + number)) { return; }
            if(!sys.HasPin(Name + "_RXD")) { sys.Lacks(this, "RXD"); return; }
            if(over) { sys.Lacks(this, "a transceiver that listens"); return; }
            if((altctl & 1u << 18) != 0) { Measure(frame); return; }

            uint value = frame.Value, ninth = (uint)Math.Max(0, frame.Ninth);
            if(frame.Rate > 0 && far != null) { far.Hear(value, 5 + (int)(line & 3), Rate(), false); }                         // says so when they differ
            if(frame.Rate > 0)                     // each bit is looked at in its middle, by this side's rate
            {
                var data = 5 + (line & 3);
                value = 0;
                for(var i = 0; i < data; i++) { value |= frame.At(i + 1, Rate()) << i; }
                ninth = (line & 8) != 0 ? frame.At((int)data + 1, Rate()) : 0;
                if(frame.At((int)(data + 1 + (line >> 3 & 1)), Rate()) == 0) { errors |= 0x20; }      // no stop bit
            }
            var known = frame.Rate > 0 && (line & 8) != 0;
            var bus = (select & 7) == Rs485 && (altctl & 0x300) != 0;
            if(bus)                                // the bit after the data tells an address from data
            {
                var address = known && ninth == 1;
                if(address && (altctl & 0x200) != 0) { listening = value == altctl >> 24; }
                if(address && (altctl & 0x100) != 0) { control &= ~0x100u; }                   // RXOFF
                if((altctl & 0x200) != 0 ? !listening : (control & 0x100) != 0) { Update(); return; }
                if(address && (altctl & 1u << 15) != 0) { errors |= 8; }
                if(address && sys.Down && (Waker & 8) != 0 && (altctl & 0x200) != 0) { Wakes(8); }
            }
            else if(known && (line & 0x80) == 0 && ninth != ParityOf(value)) { errors |= 0x10; }
            if(fifo.Count >= 16) { sys.Lacks(this, "a read in time"); errors |= 1; }
            else { fifo.Enqueue(value | ((line & 0x88) == 0x88 ? ninth << 8 : 0)); }
            if((inten & 0x8000) == 0 && sys.Listens(request + 1)) { sys.Lacks(this, "PDMA enable UART_INTEN_RXPDMAEN"); }
            timeout = false;
            if((inten & 0x800) != 0 && (toic & 0xFF) != 0) { Run(quiet, toic & 0xFF); }
            if(sys.Down && (Waker & 4) != 0 && fifo.Count >= Level) { Wakes(4); }
            Update();
        }

        private void Measure(SimoraNumicroFrame frame)          // auto-baud: from the start bit's edge to the first rising edge, divided by 2^ABRDBITS; this byte is not kept
        {
            var low = 1;
            while(low <= frame.Data && (frame.Value >> low - 1 & 1) == 0) { low++; }
            if(low == frame.Data + 1 && frame.Ninth == 0) { low++; }
            var count = low / (frame.Rate > 0 ? frame.Rate : Rate()) * Source() / (1 << (int)(altctl >> 19 & 3));
            altctl &= ~(1u << 18);
            if(count > 0xFFFF) { errors |= 4; }
            else
            {
                errors |= 2;
                baud = (baud & 0x0F000000) | 0x30000000 | (uint)count;     // figure 6.13-3: BRD = m / 2^n, the count itself, though the divider adds 2
                if(count < 98) { sys.Lacks(this, "an exact baud rate"); }    // 2 of 100 clocks and more
            }
            Update();
        }

        private uint Waker { get { return other[0x40 / 4] & (number % 4 < 2 ? 0x1Fu : 3u); } }      // UART_WKCTL; UART2, 3, 6 and 7 have two sources

        private void Wakes(uint flag)
        {
            woke |= flag;
            sys.Wake();
            Update();
        }

        // --- sending ---

        private void Next()                        // the first byte of the FIFO into the shift register
        {
            if(Busy || send.Count == 0 || (select & 8) != 0 || (sys.Down && Rate() < 1)) { return; }
            if((inten & 0x2000) != 0 && ctsHigh == (ctsActive != 0)) { sys.Lacks(this, "an active nCTS"); return; }
            sys.Sync();
            shift = send.Dequeue();
            sending = true;
            cut = -1;
            bits = FrameBits();
            Rts();
            silent = de != null && !sys.OutputHigh(de.Item1, de.Item2);
            Run(tx, bits);
            var one = (select & 7) == OneWire;
            if(one && rx.Enabled) { conflict = true; }
            if(peer != null && sending && sys.HasPin(Name + (one ? "_RXD" : "_TXD")))
            {
                peer.Take(new SimoraNumicroFrame { Value = shift & (32u << (int)(line & 3)) - 1, Bits = 5 + (int)(line & 3), Rate = Rate(), Ninth = (line & 8) == 0 ? -1 : (int)((line & 0x80) != 0 ? shift >> 8 & 1 : ParityOf(shift & 0xFF)) });
            }
        }

        private void Sent()
        {
            tx.Enabled = false;
            if(gap) { gap = false; Next(); Rts(); Update(); return; }
            if(!sending) { return; }
            sending = false;
            if(sys.Down && Rate() < 1) { sys.Lacks(this, "time to send its last byte"); Rts(); return; }
            Leave();
            if((toic >> 8) != 0)                   // DLY: bit times between the stop bit and the next start bit, or the end of nRTS
            {
                gap = true;
                Run(tx, toic >> 8);
            }
            Next();
            Rts();
            Update();
        }

        private void Leave()                       // the byte is out: to the console or a service
        {
            var value = shift & 0xFF;
            if(!sys.HasPin(Name + ((select & 7) == OneWire ? "_RXD" : "_TXD"))) { sys.Lacks(this, (select & 7) == OneWire ? "RXD" : "TXD"); return; }
            if(de != null)
            {
                answerFrom = machine.ElapsedVirtualTime.TimeElapsed + TimeInterval.FromMicroseconds((ulong)(3.5e6 * bits / Rate()));
                if(silent) { sys.Lacks(this, "a transceiver that drives"); return; }
                if(cut >= 0 && cut < 5.5 + (line & 3))
                {
                    sys.Lacks(this, "a transceiver that drives to the end");
                    if(cut < 0.5) { return; }          // not even a start bit
                    value |= 0xFFu << (int)Math.Max(0, Math.Ceiling(cut - 1.5)) & 0xFF;        // the line floats high for the rest
                }
            }
            if(far == null) { TransmitCharacter((byte)value); return; }
            foreach(var heard in far.Hear(value & (32u << (int)(line & 3)) - 1, 5 + (int)(line & 3), Rate(), true))
            {
                if(heard.Item2) { TransmitCharacter((byte)heard.Item1); }
            }
        }

        // --- nRTS, nCTS ---

        private bool RtsActive()
        {
            if((select & 7) == Rs485 && (altctl & 0x400) != 0) { return Busy; }                // AUD: the driver is on while a byte goes out
            if((select & 7) == OneWire && Busy) { return false; }
            if((select & 7) != Rs485 && (inten & 0x1000) != 0) { return fifo.Count < new[] { 1, 4, 8, 14 }[Math.Min(3, control >> 16 & 0xF)]; }
            return (modem & 2) == 0;
        }

        private bool RtsHigh() { return RtsActive() != ((modem & 0x200) != 0); }

        private void Rts()
        {
            var high = RtsHigh();
            if(rtsTold && high == rtsWas) { return; }
            rtsTold = true;
            rtsWas = high;
            sys.Drive(Name + "_nRTS", high);
            if(peer != null && sys.HasPin(Name + "_nRTS") && sys.HasPin(peer.CtsSignal)) { peer.Cts(high); }
        }

        public void Cts(bool high)
        {
            if(high == ctsHigh) { return; }
            ctsHigh = high;
            ctsChanged = true;
            if(sys.Down && (Waker & 1) != 0) { Wakes(1); }
            Next();
            Update();
        }

        // --- the rest ---

        private uint Flags()
        {
            return (fifo.Count >= Level ? 1u : 0) | (send.Count == 0 ? 2u : 0) | ((errors & 0x78) != 0 ? 4u : 0) | (ctsChanged ? 8u : 0) | (timeout ? 0x10u : 0) | ((errors & 0x1000001) != 0 ? 0x20u : 0)
                 | (woke != 0 ? 0x40u : 0) | (conflict ? 0x10000u : 0) | (send.Count == 0 && !Busy ? 1u << 22 : 0);
        }

        private int Level { get { return new[] { 1, 4, 8, 14 }[Math.Min(3, control >> 4 & 0xF)]; } }

        private bool Busy { get { return sending || gap; } }

        private bool Held { get { return (inten & 4) != 0 && (errors & 0x70) != 0; } }        // the line status interrupt stops the requests until its flag is cleared

        private string Name { get { return "UART" + number; } }

        private void Update()
        {
            Rts();
            if((inten & 0xC000) != 0) { sys.Ask(); }
            IRQ.Set(((Flags() & inten & 0x41007F) != 0 || ((errors & 6) != 0 && (inten & 1u << 18) != 0)) && !sys.Down);
        }

        private double Source()
        {
            var c1 = sys.Reg(0x214);
            var c3 = sys.Reg(0x21C);
            var sel = new[] { c1 >> 24, c1 >> 28, c3 >> 24, c3 >> 28, c3 >> 16, c3 >> 20, c3 >> 8, c3 >> 12 }[number] & 7;
            var div = number < 2 ? sys.Reg(0x220) >> 8 + 4 * number : sys.Reg(0x230) >> 4 * (number - 2);
            var hz = sel == 0 ? sys.Hxt : sel == 1 ? sys.Pll() : sel == 2 ? sys.Lxt : sel == 3 ? sys.Hirc : sel == 5 ? sys.Lirc : sys.Pclk(number % 2);
            return (double)hz / ((div & 0xF) + 1);
        }

        private double Rate()
        {
            var clock = Source();
            var brd = (baud & 0xFFFF) + 2.0;
            return (baud >> 28 & 3) == 3 ? clock / brd : (baud >> 28 & 3) == 2 ? clock / brd / ((baud >> 24 & 0xF) + 1) : clock / brd / 16;
        }

        private uint FrameBits() { return 1 + 5 + (line & 3) + (line >> 3 & 1) + ((line & 4) != 0 ? 2u : 1u); }

        private uint ParityOf(uint value)          // UART_LINE: EPE even, SPE a fixed bit
        {
            var even = (line & 0x10) != 0;
            if((line & 0x20) != 0) { return even ? 0u : 1u; }
            var ones = 0u;
            for(var i = 0; i < 5 + (line & 3); i++) { ones ^= value >> i & 1; }
            return even ? ones : ones ^ 1;
        }

        private void Run(LimitTimer timer, uint length, double rate = 0)
        {
            if(rate <= 0) { rate = Rate(); }
            if(rate < 1) { this.Log(LogLevel.Error, "Simora: the UART's clock source is off: nothing is sent or received"); sending = sending && timer != tx; gap = gap && timer != tx; return; }
            timer.Limit = (ulong)Math.Max(1, Math.Round(length * 48e6 / rate));
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(IMachine machine, string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 48000000, this, name, 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private void Clear()
        {
            tx.Reset();
            rx.Reset();
            quiet.Reset();
            tx.EventEnabled = rx.EventEnabled = quiet.EventEnabled = true;
            inten = line = errors = toic = select = woke = 0;
            control = 0x101;
            modem = 0x200;
            ctsActive = 0x100;
            altctl = 0xC;
            shift = 0;
            baud = 0x0F000000;
            sending = timeout = gap = silent = listening = conflict = ctsChanged = rtsTold = false;
            cut = -1;
            fifo.Clear();
            send.Clear();
            Array.Clear(other, 0, other.Length);
            IRQ.Set(false);
        }

        private const uint Rs485 = 3, OneWire = 4;
        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly int number, request;
        private readonly LimitTimer tx, rx, quiet;
        private readonly Queue<uint> fifo = new Queue<uint>(), send = new Queue<uint>();       // bit 8: the parity bit
        private readonly Queue<SimoraNumicroFrame> wire = new Queue<SimoraNumicroFrame>();
        private readonly uint[] other = new uint[32];
        private ISimoraNumicroLine peer;
        private Tuple<int, int> de;
        private SimoraOtherSide far;
        private TimeInterval answerFrom;
        private double cut;                        // bit times of the byte until DE went low, -1: it did not
        private uint inten, control, line, errors, toic, baud, select, woke, modem, ctsActive, altctl, shift, bits;
        private bool sending, gap, timeout, silent, talkedOver, listening, conflict, ctsHigh, ctsChanged, rtsTold, rtsWas, pausing;
    }

    // What a UART and a USCI put on each other's RXD line.
    public struct SimoraNumicroFrame
    {
        public uint Value;
        public int Bits;           // of data; 0: eight
        public double Rate;        // of the sender; 0: the receiver's
        public int Ninth;          // the bit after the data, -1: none
        public bool Answer;        // from a service on an RS-485 line
        public bool Inverted;      // the line idles low
        public bool Break;         // low all the time

        public int Data { get { return Bits == 0 ? 8 : Bits; } }
        public uint Length { get { return (uint)(Data + (Ninth >= 0 ? 3 : 2)); } }

        public uint At(int bit, double rate)       // the level in the middle of a bit of the receiver, counted from the start bit
        {
            var n = (int)Math.Floor((bit + 0.5) / rate * Rate);
            var level = Break || n == 0 ? 0u : n <= Data ? Value >> n - 1 & 1 : n == Data + 1 && Ninth >= 0 ? (uint)Ninth : 1u;
            return Inverted ? level ^ 1 : level;
        }
    }

    public interface ISimoraNumicroLine : IPeripheral
    {
        ISimoraNumicroLine Peer { set; }
        string CtsSignal { get; }
        void Take(SimoraNumicroFrame frame);
        void Cts(bool high);
    }

    // USCI0 and USCI1 (manual 6.17 to 6.20) as a UART, as an SPI master or as an I2C master, by FUNMODE: one word waiting beside the one in the shift register, two received ones.
    // UART: 4 to 16 bits of data, parity, sticky parity, breaks, nRTS and nCTS, RS-485 direction, auto-baud, waking by data and nCTS. SPI: 4 to 16 bits a word, its own slave
    // select (by hand and automatic). I2C: every step begins with PTRG and ends with its flag in PROTSTS (figures 6.20-13 and 6.20-14). Not modelled: SPI as a slave and in half
    // duplex, I2C as a slave, the monitor.
    public class SimoraNumicroUsci : UARTBase, IPeripheralContainer<ISPIPeripheral, NullRegistrationPoint>, IPeripheralContainer<II2CPeripheral, NumberRegistrationPoint<int>>, IDoubleWordPeripheral, IKnownSize, ISimoraNumicroLine
    {
        public SimoraNumicroUsci(IMachine machine, SimoraNumicroSys sys, int number) : base(machine)
        {
            this.machine = machine;
            this.sys = sys;
            this.number = number;
            unit = "USCI" + number;
            IRQ = new GPIO();
            tx = Clock("simora-numicro-usci-tx", Sent);
            rx = Clock("simora-numicro-usci-rx", Arrived);
            bus = Clock("simora-numicro-usci-spi", Shifted);
            line = Clock("simora-numicro-usci-i2c", () => { line.Enabled = false; var d = then; then = null; if(d != null) { d(); } Update(); });
            late = Clock("simora-numicro-usci-i2cto", () => { late.Enabled = false; flags |= 0x20; Update(); });
            sys.Add(Gate, Clear);
            sys.Holds(this, () => woke);
            sys.Blocks.Add(() => (regs[Wkctl] & 4) != 0 && (sending || rx.Enabled || busy));
            sys.ClocksChanged += () => { Next(); Pump(); Update(); };
            sys.PinsChanged += () => { if(peer == null) { ctsHigh = sys.InputHigh(CtsSignal); } rtsTold = false; Select(); Next(); Update(); };
            sys.PinChanged += (port, pin) => { if(mode == Uart && sys.Carries(CtsSignal, port, pin)) { Cts(sys.Level(port, pin)); } };
            request = 10 + 2 * number;
            sys.Requests[request] = Tuple.Create<IPeripheral, Func<bool>>(this, () => (regs[Pdmactl] & 0xA) == 0xA && On && mode != I2c && !waiting);
            sys.Requests[request + 1] = Tuple.Create<IPeripheral, Func<bool>>(this, () => (regs[Pdmactl] & 0xC) == 0xC && fifo.Count > 0 && !held);
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public override Bits StopBits { get { return (regs[Protctl] & 1) != 0 ? Bits.Two : Bits.One; } }
        public override Parity ParityBit { get { return !HasParity ? Parity.None : (regs[Protctl] & 4) != 0 ? Parity.Even : Parity.Odd; } }
        public override uint BaudRate { get { return (uint)Math.Round(Rate()); } }

        public override void Reset()
        {
            base.Reset();
            wire.Clear();
            if(part != null) { part.Reset(); }
            foreach(var slave in slaves.Values) { slave.Reset(); }
            Clear();
        }

        // --- what is around the unit (renode.py) ---

        public void Put(uint value, double rate, int ninth) { Take(new SimoraNumicroFrame { Value = value & 0xFF, Rate = rate, Ninth = ninth }); }
        public ISimoraNumicroLine Peer { set { peer = value; } }
        public void Join(ISimoraNumicroLine other) { peer = other; other.Peer = this; }
        public string CtsSignal { get { return unit + "_CTL0"; } }

        public void Register(ISPIPeripheral peripheral, NullRegistrationPoint registrationPoint)
        {
            if(part != null) { throw new Antmicro.Renode.Exceptions.RegistrationException("there is a part on this SPI already"); }
            part = peripheral;
            machine.RegisterAsAChildOf(this, peripheral, registrationPoint);
        }

        public void Unregister(ISPIPeripheral peripheral)
        {
            part = null;
            machine.UnregisterAsAChildOf(this, peripheral);
        }

        public IEnumerable<NullRegistrationPoint> GetRegistrationPoints(ISPIPeripheral peripheral) { return part == null ? new NullRegistrationPoint[0] : new[] { NullRegistrationPoint.Instance }; }
        IEnumerable<IRegistered<ISPIPeripheral, NullRegistrationPoint>> IPeripheralContainer<ISPIPeripheral, NullRegistrationPoint>.Children
        {
            get { return part == null ? new IRegistered<ISPIPeripheral, NullRegistrationPoint>[0] : new[] { Registered.Create(part, NullRegistrationPoint.Instance) }; }
        }

        public void Register(II2CPeripheral peripheral, NumberRegistrationPoint<int> registrationPoint)
        {
            if(slaves.ContainsKey(registrationPoint.Address)) { throw new Antmicro.Renode.Exceptions.RegistrationException("there is a part at this I2C address already"); }
            slaves[registrationPoint.Address] = peripheral;
            machine.RegisterAsAChildOf(this, peripheral, registrationPoint);
        }

        public void Unregister(II2CPeripheral peripheral)
        {
            foreach(var at in slaves.Where(s => s.Value == peripheral).Select(s => s.Key).ToArray()) { slaves.Remove(at); }
            machine.UnregisterAsAChildOf(this, peripheral);
        }

        public IEnumerable<NumberRegistrationPoint<int>> GetRegistrationPoints(II2CPeripheral peripheral) { return slaves.Where(s => s.Value == peripheral).Select(s => new NumberRegistrationPoint<int>(s.Key)).ToArray(); }
        IEnumerable<IRegistered<II2CPeripheral, NumberRegistrationPoint<int>>> IPeripheralContainer<II2CPeripheral, NumberRegistrationPoint<int>>.Children
        {
            get { return slaves.Select(s => Registered.Create(s.Value, new NumberRegistrationPoint<int>(s.Key))).ToArray(); }
        }

        // --- registers ---

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, Gate)) { return 0; }
            switch(offset)
            {
            case 0x00: return mode;
            case 0x30: return 0;
            case 0x34:
                if(mode == I2c) { return shift; }
                var value = fifo.Count > 0 ? fifo.Dequeue() : 0u;
                if(!sys.ByDma) { held = false; }
                Update();
                return value;
            case 0x3C: return (fifo.Count == 0 ? 1u : 0) | (fifo.Count == 2 ? 2u : 0) | (lost ? 8u : 0) | (waiting ? 1u << 9 : 1u << 8);
            case 0x58: return woke ? 1u : 0;
            case 0x64: return flags | (mode == Uart ? (rx.Enabled ? 1u << 10 : 0) | (ctsHigh ? 3u << 16 : 0) : mode == Spi && On && (waiting || busy) ? 1u << 17 : mode != I2c ? 0 : owner ? 0x40u : Held() ? 0x40040u : 0);
            default: return regs[(offset & 0x7F) / 4];
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, Gate)) { return; }
            switch(offset)
            {
            case 0x00:
                value &= 7;
                if(value == mode) { return; }
                if(value != 0 && mode != 0) { sys.Lacks(this, "FUNMODE 0"); }
                Stop();
                mode = value;
                if(mode > 1 && regs[Protctl] == 0x300) { regs[Protctl] = 0; }      // the reset value is another one in each protocol's chapter
                sys.OnI2c(unit, mode == I2c);
                break;
            case 0x30:
                if(!On) { sys.Lacks(this, "PROTEN"); }
                if(mode == I2c) { next = value & 0xFF; return; }
                if(waiting) { this.Log(LogLevel.Warning, "Simora: a word written to {0}_TXDAT while TXFULL replaces the one that waits", unit); }
                next = value & 0x1FFFF;
                waiting = true;
                break;
            case 0x34: return;
            case 0x54:
                if(mode == I2c && (value & 1) != 0) { this.Log(LogLevel.Error, "Simora: waking by an I2C address on the {0} is not modelled", unit); }
                regs[Wkctl] = value;
                break;
            case 0x38:
                regs[14] = value & 0x4040;
                if((value & 0x10080) != 0) { waiting = false; }
                if((value & 0x10000) != 0) { tx.Enabled = bus.Enabled = sending = busy = false; }
                if((value & 0x28000) != 0) { fifo.Clear(); held = false; }
                if((value & 0x20000) != 0 && rx.Enabled) { rx.Enabled = false; if(!tail) { wire.Dequeue(); } if(wire.Count > 0) { Hear(); } }
                break;
            case 0x3C: if((value & 8) != 0) { lost = false; } break;
            case 0x40: regs[Pdmactl] = value & 0xE; break;
            case 0x58: if((value & 1) != 0) { woke = false; } break;
            case 0x5C: Protocol(value); break;
            case 0x64:
                if(mode == Uart && (value & 0xE0) != 0) { value |= 0xE0; }          // one of the three clears them all
                if(mode == Uart && (value & 0x200) != 0) { value |= 0x800; }
                flags &= ~value;
                Begin();
                break;
            default: regs[(offset & 0x7F) / 4] = value; break;
            }
            Select();
            Next();
            Pump();
            Update();
        }

        private void Protocol(uint value)
        {
            var was = regs[Protctl];
            regs[Protctl] = value;
            if(mode == I2c) { Trigger(value); return; }
            if(mode == Uart)
            {
                if((value & ~was & 0x40) != 0) { edges = 0; }
                if((value & ~was & 1u << 29) != 0 && peer != null && sys.HasPin(unit + "_DAT1")) { peer.Take(new SimoraNumicroFrame { Break = true, Rate = Rate(), Ninth = -1 }); }
            }
            else if(mode == Spi)
            {
                if(((value ^ was) & 0x7000) != 0) { waiting = false; fifo.Clear(); }
                if((value & 1) != 0 || (value & 0x7000) != 0) { this.Log(LogLevel.Error, "Simora: SPI on the {0} as a slave or in half duplex (USPI_PROTCTL 0x{1:X}) is not modelled", unit, value); }
            }
        }

        // --- UART: receiving ---

        protected override void CharWritten()      // a byte of the console or a service: at the receiver's own rate
        {
            byte value;
            while(TryGetCharacter(out value)) { wire.Enqueue(new SimoraNumicroFrame { Value = value, Ninth = -1 }); }
            if(!rx.Enabled && wire.Count > 0) { Hear(); }
        }

        protected override void QueueEmptied()
        {
        }

        public void Take(SimoraNumicroFrame frame)
        {
            wire.Enqueue(frame);
            if(!rx.Enabled) { Hear(); }
        }

        private void Hear()                        // the next byte's start bit
        {
            if(sys.Down && mode == Uart)           // no clock: the start bit can wake the chip, and WAKECNT says how late the clock was
            {
                if((regs[Wkctl] & 1) == 0 || (regs[Protctl] & 0x200) == 0 || !sys.HasPin(unit + "_DAT0"))
                {
                    sys.Lacks(this, "ears while the chip sleeps");
                    wire.Clear();
                    return;
                }
                Wakes();
                if((regs[Protctl] >> 11 & 0xF) == 0)
                {
                    sys.Lacks(this, "WAKECNT");
                    wire.Dequeue();
                    if(wire.Count == 0) { return; }
                }
            }
            if(mode != Uart || !On || Rate() < 1)
            {
                if(mode != 0 || sys.HasPin(unit + "_DAT0")) { sys.Lacks(this, mode == Spi || mode == I2c ? "FUNMODE 2" : "PROTEN"); }
                wire.Clear();
                return;
            }
            var frame = wire.Peek();
            flags |= 8;
            tail = false;
            Run(rx, (frame.Rate > 0 ? frame.Length : FrameBits()) - 0.5, frame.Rate);          // the stop bit is looked at in its middle
            Update();
        }

        private void Arrived()
        {
            rx.Enabled = false;
            if(tail || wire.Count == 0)            // the other half of the stop bit
            {
                tail = false;
                if(wire.Count > 0) { Hear(); }
                return;
            }
            var frame = wire.Dequeue();
            var deaf = sys.Down;                   // the clock stopped in the middle of it
            tail = true;
            Run(rx, 0.5, frame.Rate > 0 ? frame.Rate : Math.Max(1, Rate()));
            if(deaf) { sys.Lacks(this, "ears while the chip sleeps"); return; }
            if(mode != Uart || !On || !sys.Clocked(this, Gate)) { return; }
            if(!sys.HasPin(unit + "_DAT0")) { sys.Lacks(this, "RXD"); return; }
            if((regs[Datin] & 0x10) == 0) { sys.Lacks(this, "EDGEDET"); return; }
            var upside = (regs[Datin] & 4) != 0;
            if(frame.Rate <= 0 && upside) { sys.Lacks(this, "ININV 0"); return; }
            frame.Inverted ^= upside;
            if(frame.Inverted) { sys.Lacks(this, "ININV like the sender"); }
            if((regs[Protctl] & 0x40) != 0) { Measure(frame); return; }

            uint value = frame.Value, state = 0;
            if(frame.Rate > 0)                     // each bit is looked at in its middle, by this side's rate
            {
                value = 0;
                for(var i = 0; i < Width; i++) { value |= frame.At(i + 1, Rate()) << i; }
                var ninth = HasParity ? frame.At(Width + 1, Rate()) : 0;
                if(HasParity && ninth != (Sticky ? (regs[Protctl] & 4) != 0 ? 0u : 1u : ParityOf(value))) { state |= 1; }
                if(frame.At(Width + (HasParity ? 2 : 1), Rate()) == 0) { state |= value == 0 && ninth == 0 ? 6u : 2u; }     // no stop bit; all low: a break
            }
            if(!LsbFirst) { value = Reverse(value, Width); }
            flags |= 0x10 | state << 5;
            if(state != 0) { held = true; }        // PDMA waits until the CPU has read this word (6.17.4.9)
            Keep((value & Mask) | state << 13);
            Update();
        }

        private void Keep(uint word)
        {
            if(fifo.Count >= 2) { lost = true; if(mode == Uart) { sys.Lacks(this, "room for a third word"); } }      // an SPI that only writes leaves its buffer full
            else { fifo.Enqueue(word); }
            if((regs[Pdmactl] & 0xC) != 0xC && sys.Listens(request + 1)) { sys.Lacks(this, "PDMA enable USCI_PDMACTL"); }
        }

        // Auto-baud, figure 6.18-5: the timing counter counts from 0 to N between two falling edges, half of N is BRDETITV and after the fourth time CLKDIV. For 0x55 that is
        // two bits. The frame is not kept.
        private void Measure(SimoraNumicroFrame frame)
        {
            var falls = new List<int> { 0 };
            var rate = frame.Rate > 0 ? frame.Rate : Rate();
            var clock = (regs[Brgen] & 0x20) != 0 ? Prot() / (Divider + 1) : Prot();
            for(var bit = 1; bit <= frame.Data; bit++)
            {
                if((frame.Value >> bit - 1 & 1) == 0 && (bit == 1 ? 0 : frame.Value >> bit - 2 & 1) != 0) { falls.Add(bit); }
            }
            if((regs[Brgen] & 0x10) == 0) { sys.Lacks(this, "TMCNTEN"); return; }
            if(falls.Count < 5) { sys.Lacks(this, "four falling edges"); }
            for(var i = 1; i < falls.Count && edges < 4; i++)
            {
                var count = (int)Math.Floor((falls[i] - falls[i - 1]) / rate * clock + 1e-6) - 1;
                if(count > 0x3FF) { flags |= 0x800; count = 0x3FF; }
                count = Math.Max(0, count) / 2;
                regs[Protctl] = (regs[Protctl] & ~0x1FF0000u) | (uint)count << 16;
                flags |= 0x200;
                if(++edges < 4) { continue; }
                regs[Protctl] &= ~0x40u;
                regs[Brgen] = (regs[Brgen] & ~0x3FF0000u) | (uint)count << 16;
                if(Math.Abs(Rate() / rate - 1) > 0.02) { sys.Lacks(this, "CLKDIV like DSCNT"); }
            }
            Update();
        }

        private void Wakes()
        {
            woke = true;
            sys.Wake();
            Update();
        }

        // --- UART: sending ---

        private void Next()
        {
            if(sending || !waiting || mode != Uart || !On || Rate() < 1) { return; }
            if((regs[Protctl] & 0x10) != 0 && ctsHigh != ((regs[Ctlin] & 4) != 0)) { sys.Lacks(this, "an active nCTS"); return; }
            sys.Sync();
            shift = next;
            waiting = false;
            sending = true;
            flags |= 2;
            Rts();
            Run(tx, FrameBits());
            if(peer != null && sys.HasPin(unit + "_DAT1"))
            {
                peer.Take(new SimoraNumicroFrame { Value = LsbFirst ? shift & Mask : Reverse(shift, Width), Bits = Width, Rate = Rate(), Ninth = !HasParity ? -1 : (int)(Sticky ? shift >> 15 & 1 : ParityOf(shift)),
                                                   Inverted = (regs[Linectl] & 0x20) != 0, Break = (regs[Protctl] & 1u << 29) != 0 });
            }
        }

        private void Sent()
        {
            tx.Enabled = false;
            if(!sending) { return; }
            sending = false;
            if(sys.Down) { sys.Lacks(this, "time to send its last byte"); Rts(); return; }
            flags |= 4;
            if(!sys.HasPin(unit + "_DAT1")) { sys.Lacks(this, "TXD"); }
            else if((regs[Protctl] & 1u << 29) == 0)
            {
                if(!LsbFirst) { sys.Lacks(this, "LSB first"); }
                if(peer == null && (regs[Linectl] & 0x20) != 0) { sys.Lacks(this, "DATOINV 0"); }
                else { TransmitCharacter((byte)(LsbFirst ? shift & Mask : Reverse(shift, Width))); }
            }
            Next();
            Rts();
            Update();
        }

        private void Rts()                         // CTL1. The samples for RS-485 invert it for a transceiver's DE: active while a word goes out
        {
            if(mode != Uart) { return; }
            var how = regs[Protctl] & 0x28;
            var active = how == 8 ? fifo.Count < 2 : how == 0x20 && sending;
            var high = active == ((regs[Linectl] & 0x80) != 0);
            if(rtsTold && high == rtsWas) { return; }
            rtsTold = true;
            rtsWas = high;
            sys.Drive(unit + "_CTL1", high);
            if(peer != null && sys.HasPin(unit + "_CTL1") && sys.HasPin(peer.CtsSignal)) { peer.Cts(high); }
        }

        public void Cts(bool high)
        {
            if(high == ctsHigh) { return; }
            ctsHigh = high;
            if(sys.Down && mode == Uart && (regs[Wkctl] & 1) != 0 && (regs[Protctl] & 0x400) != 0) { Wakes(); }
            Next();
            Update();
        }

        // --- SPI master: DAT0 is MOSI, DAT1 is MISO, CTL0 the slave select ---

        public ulong BusHz() { return (ulong)(Sample() / 2); }
        public int SpiMode() { return (int)(regs[Protctl] >> 6 & 3); }         // MODE0 to MODE3 are the usual four (table 6.19-1)

        private void Pump()
        {
            if(busy || !waiting || mode != Spi || !On || (regs[Protctl] & 0x7001) != 0) { return; }
            var hz = BusHz();
            if(hz == 0) { return; }
            sys.Sync();
            shift = next;
            waiting = false;
            busy = true;
            flags |= 0xA;
            Select();
            bus.Frequency = 2 * hz;
            bus.Limit = (ulong)(2 * Width) + 2 * Pause + 1;            // and (SUSPITV + 0.5) clocks before the next
            bus.ResetValue();
            bus.Enabled = true;
        }

        private void Shifted()
        {
            bus.Enabled = false;
            if(!busy) { return; }
            var lacks = string.Join(" ", new[] { "SCK CLK", "MOSI DAT0", "MISO DAT1" }.Select(l => l.Split(' ')).Where(l => !sys.HasPin(unit + "_" + l[1])).Select(l => l[0]));
            if(lacks != "") { sys.Lacks(this, lacks); }
            var word = LsbFirst ? Reverse(shift, Width) : shift & Mask;           // the first bit on the wire is the highest
            if((regs[Linectl] & 0x20) != 0) { word ^= Mask; }
            if(lacks.Contains("MOSI")) { word = Mask; }
            var got = Mask;
            if(part == null) { got = sys.Wired(unit + "_DAT0", unit + "_DAT1") ? word : Mask; }
            else if(Width % 8 != 0) { this.Log(LogLevel.Error, "Simora: words of {0} bits to a part on the {1}'s SPI are not modelled (8 and 16 are)", Width, unit); }
            else if(!lacks.Contains("SCK"))
            {
                got = 0;
                for(var at = Width - 8; at >= 0; at -= 8) { got |= (uint)part.Transmit((byte)(word >> at)) << at; }
            }
            if(lacks.Contains("MISO")) { got = Mask; }
            if((regs[Datin] & 4) != 0) { got ^= Mask; }
            busy = false;
            flags |= 0x14;
            Keep(LsbFirst ? Reverse(got, Width) : got);
            if(Pause >= 3 || !waiting) { Select(); }         // automatic select: low through a burst when the pause is shorter than 3.5 clocks
            Update();                                        // the PDMA brings the next word
            Pump();
            Update();
        }

        private void Select()
        {
            if(mode != Spi || (regs[Protctl] & 1) != 0) { return; }
            var active = (regs[Protctl] & 8) != 0 ? busy : (regs[Protctl] & 4) != 0;
            sys.Drive(unit + "_CTL0", active != ((regs[Linectl] & 0x80) != 0));
        }

        // --- I2C master: DAT0 is SDA, CLK is SCL ---

        public Func<bool> BusHeld { get; set; }           // I2cHold.cs: a part holds SDA low
        public Func<int, int, int, int> Room { get; set; }   // I2cHold.cs: of the next bytes of a part, how many move before it holds SCL

        public void StopSeen()                            // I2cHold.cs: the part lets go
        {
            if(!halted) { Begin(); return; }
            halted = false;
            if((regs[Protctl] & 4) != 0) { Step(1, Stopped); } else { Step(9, reading ? (Action)Read : Written); }
        }

        private bool Halted()                             // the part holds SCL: no flag comes, which the time-out counter sees
        {
            halted = target != null && !fresh && Room != null && Room(slave, moved, 1) == 0;
            return halted;
        }

        private void Trigger(uint value)           // PROTCTL: PTRG (write only) lets the bus go on; STA, STO and AA say with what
        {
            regs[Protctl] = value & ~0x20u;
            if(!On) { Leave(); return; }
            if((value & 0x200) != 0) { this.Log(LogLevel.Error, "Simora: the {0}'s I2C monitor (UI2C_PROTCTL MONEN) is not modelled", unit); }
            var go = (value & 0x20) != 0;
            if(go && (value & 0xE) == 2 && !owner && then == null) { this.Log(LogLevel.Error, "Simora: the {0} as an I2C slave is not modelled", unit); }
            if(then != null) { return; }
            if(!owner) { Begin(); }
            else if(!go || halted) { }
            else if((value & 0xC) != 8 && Halted()) { }
            else if((value & 4) != 0) { Step(1, Stopped); }
            else if((value & 8) != 0) { Step(1, Started); }
            else { Step(9, fresh ? (Action)Addressed : reading ? (Action)Read : Written); }
        }

        private void Begin()                       // from an idle bus; after a stop once its flag has been cleared
        {
            if(mode != I2c || !On || owner || then != null || Held()) { return; }
            if((regs[Protctl] & 4) != 0) { Step(1, Stopped); }
            else if((regs[Protctl] & 8) != 0 && (flags & 0x200) == 0) { Step(1, Started); }
        }

        private void Started()
        {
            if(Width != 8 || LsbFirst) { sys.Lacks(this, "LINECTL 0x800"); }
            Flush();
            owner = fresh = true;
            flags |= 0x100;
        }

        private void Stopped()
        {
            Finish();
            regs[Protctl] &= ~4u;
            flags |= 0x200;
        }

        // An address that no part of the board has, told once: renode.py i2c_nobody()
        private void Nobody(int address)
        {
            if(nobody[address & 0x7F]) { return; }
            nobody[address & 0x7F] = true;
            this.Log(LogLevel.Warning, "nobody at I2C address 0x{0:X2}", address & 0x7F);
        }

        private readonly bool[] nobody = new bool[128];
        private int slave, moved;                  // the part's address, its bytes since then
        private bool halted, deaf;                  // deaf: the part refused a byte, and hears nothing until the next address

        private void Addressed()
        {
            II2CPeripheral slave = null;
            fresh = false;
            var asked = (shift & 1) != 0;
            var lacks = string.Join(" ", new[] { "SCL CLK", "SDA DAT0" }.Select(l => l.Split(' ')).Where(l => !sys.HasPin(unit + "_" + l[1])).Select(l => l[0]));
            if(lacks != "") { sys.Lacks(this, lacks); }
            else if(Width == 8 && !LsbFirst)
            {
                if(!slaves.TryGetValue((int)(shift >> 1), out slave)) { Nobody((int)(shift >> 1)); }
                else if(!SimoraNumicroI2c.Accepts(slave, asked)) { slave = null; }
            }
            target = slave;
            reading = asked && slave != null;
            this.slave = (int)(shift >> 1);
            moved = 0;
            deaf = false;
            if(slave != null && Room != null) { Room(this.slave, 0, 0); }
            flags |= slave != null ? 0x2000u : 0x400u;
        }

        private void Written()
        {
            moved++;
            var took = target != null && !deaf;
            if(took) { pending.Add((byte)shift); took = !(deaf = SimoraNumicroI2c.Refuses(target, pending)); }
            flags |= took ? 0x2000u : 0x400u;
        }

        private void Read()
        {
            moved++;
            var got = target.Read(1);
            shift = got.Length > 0 ? got[0] : 0xFFu;
            flags |= (regs[Protctl] & 2) != 0 ? 0x2000u : 0x400u;
        }

        private void Flush()
        {
            if(target != null && pending.Count > 0) { target.Write(pending.ToArray()); }
            pending.Clear();
        }

        private void Finish()
        {
            Flush();
            if(target != null) { target.FinishTransmission(); }
            target = null;
            owner = fresh = reading = halted = false;
        }

        private void Leave()                       // the protocol is off: the lines are let go
        {
            line.Enabled = late.Enabled = false;
            then = null;
            Finish();
        }

        private void Step(int bits, Action done)
        {
            var hz = BusHz();
            if(hz == 0) { return; }
            sys.Sync();
            if(fresh || !reading) { shift = next; }
            then = done;
            Run(line, bits, hz);
        }

        private bool Held() { return BusHeld != null && BusHeld(); }

        // The time-out counter runs while no flag is set: (TOCNT + 1) x 32 clocks of PCLK (figure 6.20-22).
        private void Wait()
        {
            var counts = mode == I2c && On && (regs[Protctl] >> 16 & 0x3FF) != 0 && (regs[Protien] & 1) != 0 && (flags & 0x3F20) == 0;
            if(counts && !late.Enabled && sys.Pclk(number) > 0) { Run(late, ((regs[Protctl] >> 16 & 0x3FF) + 1) * 32, sys.Pclk(number)); }
            if(!counts) { late.Enabled = false; }
        }

        // --- the rest ---

        private bool On { get { return (mode == Uart || mode == Spi || mode == I2c) && regs[Protctl] >> 31 != 0; } }
        private int Gate { get { return 40 + number; } }                                          // APBCLK1 and IPRST2 bits 8 and 9
        private int Width { get { var w = (int)(regs[Linectl] >> 8 & 0xF); return w == 0 ? 16 : Math.Max(4, w); } }
        private uint Mask { get { return (1u << Width) - 1; } }
        private bool LsbFirst { get { return (regs[Linectl] & 1) != 0; } }
        private bool HasParity { get { return (regs[Protctl] & 2) != 0; } }
        private uint Pause { get { return regs[Protctl] >> 8 & 0xF; } }
        private uint Divider { get { return regs[Brgen] >> 16 & 0x3FF; } }

        private double Prot() { return (double)sys.Pclk(number) / ((regs[Brgen] & 2) != 0 ? 2 : 1); }

        private double Sample()                    // figure 6.17-9
        {
            var div = Prot() / (Divider + 1);
            switch(regs[Brgen] >> 2 & 3)
            {
            case 0: return div;
            case 1: return Prot();
            case 2: return div / 2;
            default: return sys.Pclk(number);
            }
        }

        private double Rate() { return Sample() / ((regs[Brgen] >> 8 & 3) + 1) / ((regs[Brgen] >> 10 & 0x1F) + 1); }

        private uint FrameBits() { return (uint)(1 + Width + (HasParity ? 1 : 0) + ((regs[Protctl] & 1) != 0 ? 2 : 1)); }

        private bool Sticky { get { return (regs[Protctl] & 1u << 26) != 0; } }      // bit 15 of the word is the parity bit; the receiver's check then finds the addresses (6.18.5.9)

        private uint ParityOf(uint value)
        {
            var ones = 0u;
            for(var i = 0; i < Width; i++) { ones ^= value >> i & 1; }
            return (regs[Protctl] & 4) != 0 ? ones : ones ^ 1;
        }

        private static uint Reverse(uint value, int width)
        {
            uint r = 0;
            for(var i = 0; i < width; i++) { r = r << 1 | (value >> i & 1); }
            return r;
        }

        private void Update()
        {
            Rts();
            Wait();
            if((regs[Pdmactl] & 8) != 0) { sys.Ask(); }
            var asks = (flags & regs[Inten] & 0x1E) != 0 || (lost && (regs[14] & 0x4000) != 0) || (woke && (regs[Wkctl] & 1) != 0)
                       || (mode == Uart && (((flags & 0x200) != 0 && (regs[Protien] & 2) != 0) || ((flags & 0xE0) != 0 && (regs[Protien] & 4) != 0)))
                       || (mode == I2c && ((flags >> 7 & regs[Protien] & 0x7E) != 0 || (flags >> 5 & regs[Protien] & 1) != 0));
            IRQ.Set(asks && !sys.Down);
        }

        private void Run(LimitTimer timer, double length, double rate = 0)
        {
            timer.Limit = (ulong)Math.Max(1, Math.Round(length * 48e6 / (rate > 0 ? rate : Rate())));
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 48000000, this, name, 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private void Stop()                        // another protocol, or none
        {
            foreach(var timer in new[] { tx, rx, bus, line, late }) { timer.Reset(); timer.EventEnabled = true; }
            waiting = sending = busy = lost = held = tail = rtsTold = false;
            then = null;
            Finish();
            flags = 0;
            edges = 0;
            wire.Clear();
            fifo.Clear();
        }

        private void Clear()
        {
            Stop();
            mode = shift = next = 0;
            sys.OnI2c(unit, false);
            woke = false;
            Array.Clear(regs, 0, regs.Length);
            regs[Protctl] = 0x300;                 // SUSPITV 3 as an SPI (6.19.6)
            IRQ.Set(false);
        }

        private const uint Spi = 1, Uart = 2, I2c = 4;
        private const int Inten = 1, Brgen = 2, Datin = 4, Ctlin = 8, Linectl = 11, Pdmactl = 16, Wkctl = 21, Protctl = 23, Protien = 24;       // offset / 4
        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly int number, request;
        private readonly string unit;
        private readonly LimitTimer tx, rx, bus, line, late;
        private readonly Dictionary<int, II2CPeripheral> slaves = new Dictionary<int, II2CPeripheral>();
        private readonly List<byte> pending = new List<byte>();
        private readonly Queue<uint> fifo = new Queue<uint>();
        private readonly Queue<SimoraNumicroFrame> wire = new Queue<SimoraNumicroFrame>();
        private readonly uint[] regs = new uint[32];
        private ISimoraNumicroLine peer;
        private ISPIPeripheral part;
        private II2CPeripheral target;
        private Action then;
        private uint mode, shift, next, flags;
        private int edges;
        private bool waiting, sending, busy, lost, held, tail, woke, ctsHigh, rtsTold, rtsWas, owner, fresh, reading;
    }

    // TIMER0 to TIMER3: one-shot, periodic, toggle output and continuous counting from the selected clock or of the events on TMx; capture and reset at the edges of
    // TMx_EXT or of the LIRC; inter-timer trigger (TIMER0 counts, TIMER1 measures how long that took). De-bounce of the pins is not modelled.
    public class SimoraNumicroTimer : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroTimer(IMachine machine, SimoraNumicroSys sys, int number)
        {
            this.machine = machine;
            this.sys = sys;
            this.number = number;
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 1, this, "simora-numicro-timer", Top, Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += Reached;
            lirc = new LimitTimer(machine.ClockSource, 38400, this, "simora-numicro-lirc-edge", 1, Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            lirc.LimitReached += () => Captured(true);
            sys.Timers[number] = this;
            sys.PinChanged += PinEdge;
            sys.Holds(this, () => woke);
            sys.Add(2 + number, Reset);
            sys.ClocksChanged += Follow;
        }

        public long Size { get { return 0x20; } }
        public GPIO IRQ { get; private set; }

        public void Reset()
        {
            timer.Reset();
            timer.EventEnabled = true;
            timer.AutoUpdate = true;
            ctl = 5;
            cmp = extctl = capdat = 0;
            timer.Divider = 6;
            lirc.Enabled = false;
            capif = gated = flag = woke = output = past = running = fresh = false;
            Follow();
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 2 + number)) { return 0; }
            switch(offset)
            {
            case 0x00: return ctl | (running || Counts ? 1u << 25 : 0);
            case 0x04: return cmp;
            case 0x08: return (flag ? 1u : 0) | (woke ? 2u : 0);
            case 0x0C: return Count();
            case 0x10: return capdat;
            case 0x14: return extctl;
            case 0x18: return capif ? 1u : 0;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 2 + number)) { return; }
            switch(offset)
            {
            case 0x00:
                if((value & 0x400) != 0 && number % 2 == 0) { value |= 0x1000000; }          // INTRGEN counts events
                if((value & 1u << 26) != 0) { Restart(); value &= ~(1u << 30); }
                if(((value ^ ctl) & 0xFF) != 0) { Restart(); }
                ctl = value & ~(1u << 26 | 1u << 25);
                timer.Divider = (value & 0xFF) + 1;
                Aim();
                running = timer.Enabled = ((value & 1u << 30) != 0 && (value & 0x1000000) == 0 || gated) && timer.Frequency > 1;
                Lirc();
                if((value & 1u << 30) != 0 && cmp < 2) { this.Log(LogLevel.Error, "Simora: TIMER_CMP {0} is not allowed (2 or more)", cmp); }
                break;
            case 0x04:
                cmp = value & 0xFFFFFF;
                if(Mode != Continuous) { Restart(); }
                Aim();
                break;
            case 0x08:
                if((value & 1) != 0) { flag = false; }
                if((value & 2) != 0) { woke = false; }
                break;
            case 0x14:
                extctl = value;
                if((value & 1u << 16) != 0) { this.Log(LogLevel.Error, "Simora: counting USB frames (TIMER_EXTCTL ECNTSSEL) is not modelled"); }
                Lirc();
                break;
            case 0x18:
                if((value & 1) != 0) { capif = false; }
                break;
            }
            Update();
        }

        private uint Mode { get { return ctl >> 27 & 3; } }

        // --- events on TMx, edges on TMx_EXT ---

        private bool Counts { get { return (ctl & 0x41000000) == 0x41000000; } }       // CNTEN, EXTCNTEN

        private void PinEdge(int port, int pin)
        {
            var catches = (extctl & 8) != 0 && (ctl & 1u << 16) == 0;
            if(!Counts && !catches) { return; }
            var high = sys.Level(port, pin);
            if(Counts && high == ((extctl & 1) != 0) && sys.Carries("TM" + number, port, pin)) { Event(); }
            if(catches && sys.Carries("TM" + number + "_EXT", port, pin)) { Captured(high); }
            foreach(var signal in new[] { Counts ? "TM" + number : "", catches ? "TM" + number + "_EXT" : "" }) { if(sys.Unset(signal, port, pin)) { sys.Lacks(this, signal); } }
        }

        private void Event()
        {
            sys.Sync();
            var next = timer.Value + 1;
            var trigger = (ctl & 0x400) != 0 && number % 2 == 0 ? sys.Timers[number + 1] : null;
            if(next < timer.Limit) { timer.Value = next; }
            else { timer.Value = 0; Reached(); }
            if(trigger == null) { return; }
            if(next == 1) { trigger.Gate(true); }
            if(next >= cmp)                        // the other timer has measured cmp - 1 periods
            {
                ctl &= ~(0x400u | 0x1000000 | 1u << 30);
                trigger.Gate(false);
            }
        }

        private void Gate(bool open)               // INTR_TMR_TRG of TIMER0 for TIMER1, of TIMER2 for TIMER3
        {
            gated = open;
            if(open)
            {
                Restart();
                timer.Limit = Top;
                running = timer.Enabled = timer.Frequency > 1;
                fresh = false;
                return;
            }
            running = timer.Enabled = false;
            Catch();
        }

        private void Captured(bool high)
        {
            var edge = extctl >> 1 & 3;
            if(edge == 0 && high && !lirc.Enabled || edge == 1 && !high) { return; }
            sys.Sync();
            Catch();
            if((extctl & 0x10) != 0) { Restart(); fresh = false; }
        }

        private void Catch()                       // a capture that nobody has cleared keeps its value: the new one is dropped
        {
            if(!capif) { capdat = (uint)timer.Value; }
            capif = true;
            if((ctl & 1u << 18) != 0) { Triggers(); }
            if((extctl & 0x20) != 0)
            {
                if(sys.Waiting && (ctl & 1u << 23) != 0) { woke = true; sys.Wake(); }
            }
            Update();
        }

        private void Triggers()                    // of the time-out, or of a capture (TRGSSEL); Nuvoton's samples use both without the interrupt enabled
        {
            if((ctl & 1u << 21) != 0) { sys.StartAdc(1); }
            if((ctl & 1u << 8) != 0) { sys.Ask(32 + number); }
        }

        public void Comparator(int n, bool high)   // INTERCAPSEL 0 and 1
        {
            if((extctl & 8) != 0 && (ctl & 1u << 16) != 0 && (extctl >> 8 & 7) == n) { Captured(high); }
        }

        private void Lirc()                        // INTERCAPSEL 5: edges of the 38.4 kHz oscillator, to measure it
        {
            var internals = (extctl & 8) != 0 && (ctl & 1u << 16) != 0;
            if(internals && (extctl >> 8 & 7) != 5 && (extctl >> 8 & 7) > 1) { this.Log(LogLevel.Error, "Simora: INTERCAPSEL {0} is reserved", extctl >> 8 & 7); }
            var on = internals && (extctl >> 8 & 7) == 5 && sys.Lirc > 0;
            if(on && !lirc.Enabled) { lirc.Value = 0; }
            lirc.Enabled = on;
        }

        // Bringing Renode's clock up to date at every read cost TIMER_Delay(), which reads the counter in a loop, 14 s of real time for a second:
        // that is done once per time slice, and in between the count goes on with the instructions that ran (6.5 s).
        private uint Count()
        {
            var core = CPU();
            if(core == null || !running) { return (uint)timer.Value; }
            var now = machine.ElapsedVirtualTime.TimeElapsed;
            var ins = core.ExecutedInstructions;
            if(now != slice || ins < ran || !fresh)
            {
                core.SyncTime();
                slice = machine.ElapsedVirtualTime.TimeElapsed;
                ran = ins = core.ExecutedInstructions;
                seen = timer.Value;
                last = timer.Limit - 1;
                perInstruction = timer.Frequency / (core.PerformanceInMips * 1e6) / timer.Divider;
                fresh = true;
            }
            return (uint)Math.Min(seen + (ulong)((ins - ran) * perInstruction), last);
        }

        private Antmicro.Renode.Peripherals.CPU.TranslationCPU CPU()
        {
            if(cpu == null) { cpu = machine.SystemBus.GetCPUs().OfType<Antmicro.Renode.Peripherals.CPU.TranslationCPU>().FirstOrDefault(); }
            return cpu;
        }

        private void Restart()
        {
            timer.Value = 0;
            past = false;
        }

        private void Aim()        // where the counter meets next: CMPDAT, or in continuous mode after it the end of its 24 bits
        {
            if(Mode == Continuous) { past = timer.Value >= cmp; }
            var limit = Mode == Continuous && past || cmp < 2 ? Top : cmp;
            if(timer.Limit != limit)
            {
                var at = timer.Value;
                timer.Limit = limit;
                timer.Value = Math.Min(at, limit - 1);
            }
        }

        private void Reached()
        {
            if(Mode == Continuous)
            {
                past = !past;
                timer.Limit = past ? Top : Math.Max(2u, cmp);
                timer.Value = past ? cmp : 0u;
                if(!past) { return; }      // the counter went round
            }
            flag = true;
            if((ctl & 1u << 18) == 0) { Triggers(); }
            if(Mode == 0)
            {
                running = timer.Enabled = false;
                timer.Value = 0;
                ctl &= ~(1u << 30);
            }
            if(Mode == 2)
            {
                output = !output;
                sys.Drive("TM" + number + ((ctl & 1u << 22) != 0 ? "_EXT" : ""), output);
            }
            if(sys.Waiting && (ctl & 1u << 29) != 0)
            {
                if((ctl & 1u << 23) != 0)
                {
                    woke = true;
                    sys.Wake();
                }
                else if(sys.Down) { sys.Lacks(this, "WKEN"); }
            }
            Update();
        }

        private void Follow()
        {
            var sel = sys.Reg(0x214) >> 8 + 4 * number & 7;
            var hz = sel == 0 ? sys.Hxt : sel == 1 ? sys.Lxt : sel == 2 ? sys.Pclk(number / 2) : sel == 5 ? sys.Lirc : sel == 7 ? sys.Hirc : 0;
            if(hz == 0) { running = timer.Enabled = false; hz = 1; }
            if(sys.Down && hz == 1 && (ctl >> 29 & 3) == 3 && (ctl & 1u << 23) != 0) { sys.Lacks(this, "a running source"); }
            if(timer.Frequency != hz) { timer.Frequency = hz; }
            if(((ctl & 1u << 30) != 0 && (ctl & 0x1000000) == 0 || gated) && hz > 1) { running = timer.Enabled = true; }
            Update();
        }

        private void Update()
        {
            fresh = false;
            IRQ.Set((flag && (ctl & 1u << 29) != 0 || capif && (extctl & 0x20) != 0) && !sys.Down);
        }

        private const uint Continuous = 3;
        private const ulong Top = 1UL << 24;

        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly int number;
        private readonly LimitTimer timer, lirc;
        private uint ctl = 5, cmp, extctl, capdat;
        private Antmicro.Renode.Peripherals.CPU.TranslationCPU cpu;
        private TimeInterval slice;
        private double perInstruction;
        private ulong seen, ran, last;
        private bool fresh;           // what Count() knows still holds; every write to the timer and every match ends it
        private bool flag, woke, output, past, running, capif, gated;
    }

    // WDT: the time-out interval 2^(4 + 2 TOUTSEL) clocks sets IF; RSTDSEL's delay later the chip restarts, if RSTEN. WDT_RSTCNT 0x5AA5 starts anew.
    public class SimoraNumicroWdt : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroWdt(IMachine machine, SimoraNumicroSys sys)
        {
            this.sys = sys;
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 38400, this, "simora-numicro-wdt", 16, Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += Reached;
            sys.ClocksChanged += Follow;
            sys.Holds(this, () => (ctl & 0x20) != 0);
        }

        public long Size { get { return 0x100; } }
        public GPIO IRQ { get; private set; }

        public void Reset()
        {
            timer.Reset();
            timer.EventEnabled = true;
            ctl = bitten ? 0x804u : 0x800u;
            alt = 0;
            bitten = waiting = false;
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            return !sys.Clocked(this, 0) ? 0 : offset == 0 ? ctl : offset == 4 ? alt : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 0)) { return; }
            if(offset == 8)
            {
                if(value == 0x5AA5) { Start(); }
                return;
            }
            var now = offset == 0 ? ctl : alt;
            const uint clear = 0x2C;                         // RSTF, IF, WKF: written 1
            if(!sys.Open && ((now ^ value) & ~clear) != 0)
            {
                sys.Lacks(this, "unlock WDT_" + (offset == 0 ? "CTL" : "ALTCTL"));
                this.Log(LogLevel.Error, "Simora: write of 0x{0:X8} to the protected WDT register {1} while SYS_REGLCTL is locked: ignored", value, offset);
                value = (now & ~clear) | (offset == 0 ? value & clear : 0);
            }
            if(offset == 4) { alt = value & 3; return; }
            if(offset != 0) { return; }
            var next = (value & 0x80000FD2) | (ctl & clear & ~value);
            var restart = ((next ^ ctl) & 0x80) != 0;
            var interval = ((next ^ ctl) & 0xF00) != 0;
            ctl = next;
            if(restart || (interval && !waiting)) { Start(); }
            Update();
        }

        private void Update() { IRQ.Set((ctl & 0x48) == 0x48 && !sys.Down); }

        private void Start()
        {
            waiting = false;
            timer.Limit = 1UL << (int)(4 + 2 * Math.Min(8u, ctl >> 8 & 0xF));
            timer.Value = 0;
            timer.Enabled = (ctl & 0x80) != 0 && timer.Frequency > 1;
        }

        private void Reached()
        {
            if(waiting)
            {
                timer.Enabled = false;
                bitten = true;
                this.Log(LogLevel.Warning, "Simora: the watchdog restarts the chip");
                sys.Restart(SimoraNumicroSys.WatchdogReset);
                return;
            }
            ctl |= (ctl & 0x50) == 0x50 && sys.Waiting ? 0x28u : 8u;        // WKF with WKEN and INTEN
            if((ctl & 0x50) == 0x50) { sys.Wake(); }
            else if(sys.Down && (ctl & 0x40) != 0) { sys.Lacks(this, "WKEN"); }
            Update();
            if((ctl & 2) == 0) { Start(); return; }
            waiting = true;
            timer.Limit = new ulong[] { 1026, 130, 18, 3 }[alt];
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void Follow()
        {
            var sel = sys.Reg(0x214) & 3;
            var hz = sel == 1 ? sys.Lxt : sel == 2 ? sys.Hclk() / 2048 : sel == 3 ? sys.Lirc : 0;
            if(hz == 0)
            {
                timer.Enabled = false;
                if(sys.Down && (ctl & 0xD0) == 0xD0) { sys.Lacks(this, "a running source"); }
                return;
            }
            Update();
            if(timer.Frequency != hz) { timer.Frequency = hz; }
            if((ctl & 0x80) != 0) { timer.Enabled = true; }
        }

        private readonly SimoraNumicroSys sys;
        private readonly LimitTimer timer;
        private uint ctl = 0x800, alt;
        private bool bitten, waiting;
    }

    // The RTC (manual 6.10): time and calendar in BCD, 12 and 24 hours, alarm with masks, tick of 1 to 1/128 s, both waking the chip, and FREQADJ: a second is
    // 32752 + INTEGER + FRACTION / 64 clocks of LXT or LIRC. Every reset but power-on leaves it as it is. Not there: its 1 Hz on CLKO.
    public class SimoraNumicroRtc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroRtc(IMachine machine, SimoraNumicroSys sys)
        {
            this.sys = sys;
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 32768 * 64, this, "simora-numicro-rtc", 32752 * 64, Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += Reached;
            sys.ClocksChanged += Follow;
            sys.Holds(this, () => (flags & enabled) != 0);
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }

        public void Reset() { }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 1)) { return 0; }
            switch(offset)
            {
            case 0x00: return active ? 1u : 0;
            case 0x08: return adjust;
            case 0x28: return enabled;
            case 0x2C: return flags;
            case 0x100: return lxtctl;
            }
            if(!Ready()) { return 0; }
            switch(offset)
            {
            case 0x0C: return Bcd(now.Hour, now.Minute, now.Second);
            case 0x10: return Two(now.Year % 100) << 16 | Two(now.Month) << 8 | Two(now.Day);
            case 0x14: return hours24 ? 1u : 0;
            case 0x18: return weekday;
            case 0x1C: return talm;
            case 0x20: return calm;
            case 0x24: return DateTime.IsLeapYear(now.Year) ? 1u : 0;
            case 0x30: return tick;
            case 0x34: return timeMask;
            case 0x38: return dateMask;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 1)) { return; }
            switch(offset)
            {
            case 0x00:
                if(value != 0xA5EB1357 || active) { return; }
                if(Hz == 0) { sys.Lacks(this, "LXT"); return; }
                active = true;
                Follow();
                return;
            case 0x08: adjust = value & 0x1F3F; Again(); return;
            case 0x28: enabled = value & 3; Update(); return;
            case 0x2C: if(active) { flags &= ~value; Update(); } return;
            case 0x100: lxtctl = value & 0x80; Follow(); return;
            }
            if(!Ready()) { return; }
            switch(offset)
            {
            case 0x0C:
                int hour;
                if(!Hour(value >> 16 & 0x3F, out hour) || Out(value >> 8 & 0x7F, 0, 59) || Out(value & 0x7F, 0, 59)) { Wrong("RTC_TIME", value); return; }
                now = now.Date.AddHours(hour).AddMinutes(One(value >> 8 & 0x7F)).AddSeconds(One(value & 0x7F));
                Again();
                break;
            case 0x10:
                var year = value >> 16 & 0xFF;
                var month = value >> 8 & 0x1F;
                if(Out(year, 0, 99) || Out(month, 1, 12) || Out(value & 0x3F, 1, DateTime.DaysInMonth(2000 + One(year), One(month)))) { Wrong("RTC_CAL", value); return; }
                now = new DateTime(2000 + One(year), One(month), One(value & 0x3F)) + now.TimeOfDay;
                Again();
                break;
            case 0x14: hours24 = (value & 1) != 0; break;
            case 0x18: weekday = value & 7; Again(); return;
            case 0x1C: talm = value & 0x3F7F7F; break;
            case 0x20: calm = value & 0xFF1F3F; break;
            case 0x30: tick = value & 7; Plan(Position()); return;
            case 0x34: timeMask = value & 0x3F; break;
            case 0x38: dateMask = value & 0x3F; break;
            default: return;
            }
            Compare();
        }

        private ulong Hz { get { return (lxtctl & 0x80) != 0 ? sys.Lirc : sys.Lxt; } }
        private ulong Second { get { return (32752 + (ulong)(adjust >> 8)) * 64 + (adjust & 0x3F); } }        // in 64ths of a clock

        private bool Ready()
        {
            if(active) { return true; }
            sys.Lacks(this, "INIT");
            return false;
        }

        private void Wrong(string register, uint value)           // the chip takes it and counts on from there
        {
            this.Log(LogLevel.Error, "Simora: 0x{0:X6} in {1} is no BCD time or date: not taken", value, register);
        }

        private static int One(uint bcd) { return (int)((bcd >> 4) * 10 + (bcd & 0xF)); }
        private static uint Two(int n) { return (uint)(n / 10 << 4 | n % 10); }
        private static bool Out(uint bcd, int from, int to) { return (bcd & 0xF) > 9 || bcd >> 4 > 9 || One(bcd) < from || One(bcd) > to; }

        private bool Hour(uint bcd, out int hour)                 // table 6.10-2: with 12 hours 0x12 is midnight, 0x32 noon
        {
            hour = One(hours24 ? bcd : bcd & 0x1F);
            if(hours24) { return !Out(bcd, 0, 23); }
            if(Out(bcd & 0x1F, 1, 12)) { return false; }
            hour = hour % 12 + ((bcd & 0x20) != 0 ? 12 : 0);
            return true;
        }

        private uint Bcd(int hour, int minute, int second)
        {
            var h = hours24 ? Two(hour) : Two(hour % 12 == 0 ? 12 : hour % 12) | (hour >= 12 ? 0x20u : 0);
            return h << 16 | Two(minute) << 8 | Two(second);
        }

        private void Compare()                                    // the flag comes when the time becomes the alarm's, not again while it is
        {
            int hour;
            var was = equal;
            equal = active && Hour(talm >> 16, out hour) && Same(Two(now.Hour) << 16 | Two(now.Minute) << 8 | Two(now.Second), Two(hour) << 16 | (talm & 0x7F7F), timeMask)
                && Same(Two(now.Year % 100) << 16 | Two(now.Month) << 8 | Two(now.Day), calm, dateMask);
            if(equal && !was) { Flag(1); }
        }

        private static bool Same(uint a, uint b, uint mask)
        {
            var differ = a ^ b;
            for(var digit = 0; digit < 6; digit++) { if((mask >> digit & 1) == 0 && (differ >> (digit / 2 * 8 + digit % 2 * 4) & 0xF) != 0) { return false; } }
            return true;
        }

        private void Flag(uint bit)
        {
            flags |= bit;
            if((enabled & bit) != 0) { sys.Wake(); }
            Update();
        }

        private void Update() { IRQ.Set((flags & enabled) != 0); }

        private ulong Position() { return start + timer.Value; }

        private void Again() { Plan(0); }                         // FREQADJ, TIME, CAL and WEEKDAY begin a new second

        private void Plan(ulong position)                         // to the next tick of this second
        {
            start = position;
            var part = (position * (1UL << (int)tick) / Second + 1) * Second >> (int)tick;
            timer.Enabled = false;
            timer.Limit = Math.Max(1, part - position);
            timer.Value = 0;
            timer.Enabled = active && Hz != 0;
        }

        private void Reached()
        {
            var position = start + timer.Limit;
            if(position >= Second)
            {
                position = 0;
                var day = now.Day;
                now = now.AddSeconds(1);
                if(now.Year > 2099) { now = now.AddYears(-100); }
                if(now.Day != day) { weekday = (weekday + 1) % 7; }
            }
            Plan(position);
            if(position == 0) { Compare(); }
            Flag(2);
        }

        private void Follow()
        {
            var hz = Hz;
            if(!active) { return; }
            if(hz == 0 || (sys.Reg(0x208) & 2) == 0) { timer.Enabled = false; return; }
            if(timer.Frequency != hz * 64) { timer.Frequency = hz * 64; }
            if(!timer.Enabled) { Plan(Position()); }
        }

        private readonly SimoraNumicroSys sys;
        private readonly LimitTimer timer;
        private DateTime now = new DateTime(2015, 8, 8);
        private ulong start;
        private uint adjust = 0x1000, enabled, flags, lxtctl, talm, calm, tick, timeMask, dateMask, weekday = 6;
        private bool active, equal, hours24 = true;
    }

    // I2C0, I2C1 as a master: the status codes of UM10204's classic controllers (0x08 start, 0x18 address taken, 0x28 byte taken ...). Every step
    // begins when SI is cleared and ends with SI after its time on the wire. STO clears itself. The slave side, the monitor, SMBus and PDMA are not modelled.
    public class SimoraNumicroI2c : SimpleContainer<II2CPeripheral>, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroI2c(IMachine machine, SimoraNumicroSys sys, int number) : base(machine)
        {
            this.sys = sys;
            this.number = number;
            IRQ = new GPIO();
            wire = new LimitTimer(machine.ClockSource, 1000000, this, "simora-numicro-i2c", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            wire.LimitReached += () => { wire.Enabled = false; var d = then; then = null; if(d != null) { d(); } Update(); };
            late = new LimitTimer(machine.ClockSource, 1000000, this, "simora-numicro-i2cto", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            late.LimitReached += () => { late.Enabled = false; timeout |= 1; Update(); };
            sys.Add(8 + number, Clear);
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public Func<bool> BusHeld { get; set; }           // I2cHold.cs: a part holds SDA low

        public ulong BusHz() { return sys.Pclk(number) / (4 * ((clkdiv & 0x3FF) + 1)); }

        public override void Reset()
        {
            foreach(var c in ChildCollection.Values) { c.Reset(); }
            Clear();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 8 + number)) { return 0; }
            switch(offset)
            {
            case 0x00: return ctl | (sta ? 0x20u : 0) | (sto ? 0x10u : 0) | (si ? 8u : 0);
            case 0x08: return dat;
            case 0x0C: return status;
            case 0x10: return clkdiv;
            case 0x14: return timeout;
            case 0x48: return owner || Held() ? 0x100u : 0;
            default: return other[(offset & 0x7F) / 4];
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 8 + number)) { return; }
            switch(offset)
            {
            case 0x00: Control(value); break;
            case 0x08: dat = value & 0xFF; return;
            case 0x10: clkdiv = value & 0x3FF; return;
            case 0x14:
                timeout = (value & 6) | (timeout & ~value & 1);
                Wait();
                break;
            case 0x44:
                if((value & 3) != 0) { this.Log(LogLevel.Error, "Simora: I2C with PDMA (I2C_CTL1) is not modelled"); }
                other[0x11] = value;
                return;
            case 0x50:
                if((value & 0x80) != 0) { this.Log(LogLevel.Error, "Simora: the SMBus functions (I2C_BUSCTL) are not modelled"); }
                other[0x14] = value;
                return;
            default: other[(offset & 0x7F) / 4] = value; return;
            }
            Update();
        }

        public Func<int, int, int, int> Room { get; set; }   // I2cHold.cs: of the next bytes of a part, how many move before it holds SCL

        private bool Halted()        // the part holds SCL: SI stays 0, which the time-out counter sees
        {
            halted = owner && target != null && Room != null && Room(slave, moved, 1) == 0;
            return halted;
        }

        public void StopSeen()       // I2cHold.cs: the part lets go
        {
            if(halted)
            {
                halted = false;
                if(sto) { Go(1, Stopped); } else { Next(); }
                return;
            }
            if(sta && !owner && then == null) { Go(1, Started); }
        }

        private void Control(uint value)
        {
            ctl = value & 0xC4;
            sta = (value & 0x20) != 0;
            sto |= (value & 0x10) != 0;
            if((ctl & 0x40) == 0)
            {
                Finish();
                wire.Enabled = late.Enabled = false;
                then = null;
                sta = sto = si = halted = false;
                status = 0xF8;
                return;
            }
            var cleared = (value & 8) != 0 && si;
            if(cleared) { si = false; Wait(); }
            if(si || then != null) { return; }
            if(halted || (sto || cleared && !sta) && Halted()) { return; }
            if(sto) { Go(1, Stopped); }
            else if(sta) { if(owner || !Held()) { Go(1, Started); } }
            else if(cleared && owner) { Next(); }
        }

        private void Started()
        {
            Flush();
            status = owner ? 0x10u : 0x08u;
            owner = si = true;
        }

        private void Stopped()
        {
            Finish();
            sto = false;
            status = 0xF8;
            if(sta && !Held()) { Go(1, Started); }
        }

        private void Next()
        {
            switch(status)
            {
            case 0x08: case 0x10: Go(9, Addressed); break;
            case 0x18: case 0x20: case 0x28: case 0x30:
                Go(9, () =>
                {
                    moved++;
                    var took = target != null && !deaf;
                    if(took) { pending.Add((byte)dat); took = !(deaf = Refuses(target, pending)); }
                    status = took ? 0x28u : 0x30u;
                    si = true;
                });
                break;
            case 0x40: case 0x50:
                Go(9, () =>
                {
                    moved++;
                    var got = target.Read(1);
                    dat = got.Length > 0 ? got[0] : 0xFFu;
                    status = (ctl & 4) != 0 ? 0x50u : 0x58u;
                    si = true;
                });
                break;
            }
        }

        // An address that no part of the board has, told once: renode.py i2c_nobody()
        private void Nobody(int address)
        {
            if(nobody[address & 0x7F]) { return; }
            nobody[address & 0x7F] = true;
            this.Log(LogLevel.Warning, "nobody at I2C address 0x{0:X2}", address & 0x7F);
        }

        private readonly bool[] nobody = new bool[128];
        private int slave, moved;                  // the part's address, its bytes since then
        private bool halted, deaf;                  // deaf: the part refused a byte, and hears nothing until the next address

        private void Addressed()
        {
            II2CPeripheral part = null;
            var reading = (dat & 1) != 0;
            var lacks = string.Join(" ", new[] { "SCL", "SDA" }.Where(l => !sys.HasPin("I2C" + number + "_" + l)));
            if(lacks != "") { sys.Lacks(this, lacks); }
            else if(!TryGetByAddress((int)(dat >> 1), out part)) { Nobody((int)(dat >> 1)); }
            else if(!Accepts(part, reading)) { part = null; }
            target = part;
            slave = (int)(dat >> 1);
            moved = 0;
            deaf = false;
            if(part != null && Room != null) { Room(slave, 0, 0); }
            status = reading ? (part != null ? 0x40u : 0x48u) : (part != null ? 0x18u : 0x20u);
            si = true;
        }

        internal static bool Refuses(II2CPeripheral part, List<byte> written)      // does it not acknowledge the last of these bytes? SocketI2C.cs
        {
            var ask = part.GetType().GetMethod("Refuses");
            return ask != null && (bool)ask.Invoke(part, new object[] { written });
        }

        internal static bool Accepts(II2CPeripheral part, bool reading)
        {
            var ask = part.GetType().GetMethod(reading ? "AcceptsRead" : "AcceptsWrite");
            return ask == null || (bool)ask.Invoke(part, null);
        }

        private void Flush()
        {
            if(target != null && pending.Count > 0) { target.Write(pending.ToArray()); }
            pending.Clear();
        }

        private void Finish()
        {
            Flush();
            if(target != null) { target.FinishTransmission(); }
            target = null;
            owner = false;
        }

        private void Go(int bits, Action done)
        {
            var hz = BusHz();
            if(hz == 0) { return; }
            then = done;
            wire.Frequency = hz;
            wire.Limit = (ulong)bits;
            wire.ResetValue();
            wire.Enabled = true;
        }

        private void Wait()        // the time-out counter runs while SI is 0
        {
            late.Enabled = false;
            if((timeout & 4) == 0 || si || (ctl & 0x40) == 0) { return; }
            late.Frequency = Math.Max(1, sys.Pclk(number) / ((timeout & 2) != 0 ? 4u : 1u));
            late.Limit = 1 << 14;
            late.ResetValue();
            late.Enabled = true;
        }

        private bool Held() { return BusHeld != null && BusHeld(); }

        private void Update()
        {
            if(si) { late.Enabled = false; }
            IRQ.Set((ctl & 0x80) != 0 && (si || (timeout & 1) != 0));
        }

        private void Clear()
        {
            wire.Reset();
            late.Reset();
            wire.EventEnabled = late.EventEnabled = true;
            then = null;
            target = null;
            pending.Clear();
            Array.Clear(other, 0, other.Length);
            ctl = dat = clkdiv = timeout = 0;
            status = 0xF8;
            sta = sto = si = owner = false;
            IRQ.Set(false);
        }

        private readonly SimoraNumicroSys sys;
        private readonly int number;
        private readonly LimitTimer wire, late;
        private readonly List<byte> pending = new List<byte>();
        private readonly uint[] other = new uint[32];
        private II2CPeripheral target;
        private Action then;
        private uint ctl, dat, clkdiv, timeout, status;
        private bool sta, sto, si, owner;
    }

    // SPI0 and QSPI0 (one data line) as a master: FIFOs, 8 to 32 bits a word, its own slave select (by hand and automatic) or a GPIO. A wire from MOSI to MISO (pin_wires) gives back what is sent. Not modelled: slave, I2S, half duplex, RXONLY.
    public class SimoraNumicroSpi : NullRegistrationPointPeripheralContainer<ISPIPeripheral>, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroSpi(IMachine machine, SimoraNumicroSys sys, bool quad = false) : base(machine)
        {
            this.sys = sys;
            IRQ = new GPIO();
            this.quad = quad;
            unit = quad ? "QSPI0" : "SPI0";
            wire = new LimitTimer(machine.ClockSource, 1000000, this, "simora-numicro-spi", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            wire.LimitReached += Shifted;
            late = new LimitTimer(machine.ClockSource, 1000000, this, "simora-numicro-spito", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            late.LimitReached += () => { late.Enabled = false; if(rx.Count > 0) { flags |= 1u << 12; Update(); } };
            sys.Add(Bit, Clear);
            sys.PinsChanged += Select;
            sys.Requests[quad ? 16 : 18] = Tuple.Create<IPeripheral, Func<bool>>(this, () => (other[3] & 1) != 0 && tx.Count < Depth);
            sys.Requests[quad ? 17 : 19] = Tuple.Create<IPeripheral, Func<bool>>(this, () => (other[3] & 2) != 0 && rx.Count > 0);
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }

        public ulong BusHz() { return Clock() / ((clkdiv & 0x1FF) + 1); }

        public int SpiMode()
        {
            var high = (ctl & 8) != 0;
            return (high ? 2 : 0) | ((ctl & 4) != 0 == high ? 1 : 0);      // TXNEG: data changes on the falling edge
        }

        public override void Reset()
        {
            if(RegisteredPeripheral != null) { RegisteredPeripheral.Reset(); }
            Clear();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, Bit)) { return 0; }
            switch(offset)
            {
            case 0x00: return ctl;
            case 0x04: return clkdiv;
            case 0x08: return ssctl;
            case 0x10: return fifoctl;
            case 0x14: return flags | Levels();
            case 0x30:
                var value = rx.Count > 0 ? rx.Dequeue() : 0;
                flags &= ~(1u << 12);
                Idle();
                Update();
                return value;
            default: return other[(offset & 0x7F) / 4];
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, Bit)) { return; }
            switch(offset)
            {
            case 0x00:
                if((value & 0x610000) != 0) { this.Log(LogLevel.Error, "Simora: dual, quad and two-bit transfers (QSPI_CTL 0x{0:X}) are not modelled", value); }
                if((value & 0x4C000) != 0) { this.Log(LogLevel.Error, "Simora: SPI as a slave, in half duplex or receive only (SPI_CTL 0x{0:X}) is not modelled", value); }
                ctl = value;
                Pump();
                break;
            case 0x04: clkdiv = value & 0x1FF; break;
            case 0x08: ssctl = value; Select(); break;
            case 0x0C:
                other[3] = value & 3;
                break;
            case 0x10:
                if((value & 0x101) != 0) { rx.Clear(); flags &= ~(1u << 12 | 1u << 11); late.Enabled = false; }
                if((value & 0x202) != 0) { tx.Clear(); }
                fifoctl = value & ~0x303u;
                break;
            case 0x14: flags &= ~value; break;
            case 0x20:
                if(tx.Count < Depth) { tx.Enqueue(value); }
                else { this.Log(LogLevel.Warning, "Simora: a word written to a full SPI FIFO is lost"); }
                Pump();
                break;
            case 0x60:
                if((value & 1) != 0) { this.Log(LogLevel.Error, "Simora: I2S (SPI_I2SCTL) is not modelled"); }
                other[0x18] = value;
                break;
            default: other[(offset & 0x7F) / 4] = value; break;
            }
            Update();
        }

        private int Bit { get { return quad ? 12 : 13; } }
        private int Width { get { var w = (int)(ctl >> 8 & 0x1F); return w == 0 ? 32 : w; } }
        private int Depth { get { return Width > 16 ? 4 : 8; } }

        private ulong Clock()
        {
            var sel = sys.Reg(0x218) >> (quad ? 2 : 4) & 3;
            return sel == 0 ? sys.Hxt : sel == 1 ? sys.Pll() : sel == 2 ? sys.Pclk(quad ? 0 : 1) : sys.Hirc;
        }

        private uint Levels()
        {
            return (busy || tx.Count > 0 ? 1u : 0) | (rx.Count == 0 ? 1u << 8 : 0) | (rx.Count >= Depth ? 1u << 9 : 0) | (rx.Count > (fifoctl >> 24 & 7) ? 1u << 10 : 0)
                 | (ctl & 1) << 15 | (tx.Count == 0 ? 1u << 16 : 0) | (tx.Count >= Depth ? 1u << 17 : 0) | (tx.Count <= (fifoctl >> 28 & 7) ? 1u << 18 : 0)
                 | (uint)rx.Count << 24 | (uint)tx.Count << 28;
        }

        private void Pump()
        {
            if(busy || tx.Count == 0 || (ctl & 0x40001) != 1) { return; }
            var hz = BusHz();
            if(hz == 0) { this.Log(LogLevel.Error, "Simora: the SPI unit's clock source is off: nothing is sent"); return; }
            shift = tx.Dequeue();
            busy = true;
            Select();
            wire.Frequency = 2 * hz;
            wire.Limit = (ulong)(2 * Width + 2 * (ctl >> 4 & 0xF) + 1);        // and (SUSPITV + 0.5) clocks before the next
            wire.ResetValue();
            wire.Enabled = true;
        }

        private void Shifted()
        {
            wire.Enabled = false;
            if(!busy) { return; }
            var width = Width;
            var word = (ctl & 1u << 13) != 0 ? Reverse(shift, width) : shift;
            uint got = 0;
            var lacks = string.Join(" ", new[] { "CLK", "MOSI", "MISO" }.Where(l => !sys.HasPin(unit + "_" + l + (quad && l != "CLK" ? "0" : "")))).Replace("CLK", "SCK");
            if(lacks != "") { sys.Lacks(this, lacks); }
            if(width % 8 != 0) { this.Log(LogLevel.Error, "Simora: SPI words of {0} bits are not modelled (8, 16, 24, 32 are)", width); }
            for(var n = 0; n < width / 8; n++)
            {
                var at = (ctl & 1u << 19) != 0 ? 8 * n : width - 8 - 8 * n;          // REORDER: the low byte first
                var sent = lacks.Contains("MOSI") ? (byte)0xFF : (byte)(word >> at);
                var back = RegisteredPeripheral == null && sys.Wired(unit + "_MOSI" + (quad ? "0" : ""), unit + "_MISO" + (quad ? "0" : "")) ? sent : RegisteredPeripheral == null || lacks.Contains("SCK") ? (byte)0xFF : RegisteredPeripheral.Transmit(sent);
                got |= (uint)(lacks.Contains("MISO") ? (byte)0xFF : back) << at;
            }
            if((ctl & 1u << 13) != 0) { got = Reverse(got, width); }
            busy = false;
            flags |= 2;
            if(rx.Count >= Depth) { flags |= 1u << 11; }
            else { rx.Enqueue(got); }
            if((other[3] & 2) == 0 && sys.Listens(quad ? 17 : 19)) { sys.Lacks(this, "PDMA enable SPI_PDMACTL_RXPDMAEN"); }
            if((ctl >> 4 & 0xF) >= 3 || tx.Count == 0) { Select(); }         // automatic select: low through a burst when the pause is shorter than 3.5 clocks
            Pump();
            Idle();
            Update();
        }

        private static uint Reverse(uint value, int width)
        {
            uint r = 0;
            for(var i = 0; i < width; i++) { r = r << 1 | (value >> i & 1); }
            return r;
        }

        private void Idle()      // 64 clocks of the unit without a read from a FIFO that holds something
        {
            late.Enabled = false;
            var hz = Clock();
            if(rx.Count == 0 || hz == 0) { return; }
            late.Frequency = hz;
            late.Limit = 64;
            late.ResetValue();
            late.Enabled = true;
        }

        private void Select()
        {
            var active = (ssctl & 1) != 0 && ((ssctl & 8) == 0 || busy);
            sys.Drive(unit + "_SS", active == ((ssctl & 4) != 0));
        }

        private void Update()
        {
            if(other[3] != 0) { sys.Ask(); }
            var s = flags | Levels();
            IRQ.Set(((ctl & 1u << 17) != 0 && (s & 2) != 0) || ((fifoctl & 4) != 0 && (s & 1u << 10) != 0) || ((fifoctl & 8) != 0 && (s & 1u << 18) != 0)
                    || ((fifoctl & 0x10) != 0 && (s & 1u << 12) != 0) || ((fifoctl & 0x20) != 0 && (s & 1u << 11) != 0));
        }

        private void Clear()
        {
            wire.Reset();
            late.Reset();
            wire.EventEnabled = late.EventEnabled = true;
            ctl = 0x34;
            fifoctl = 0x22000000;
            clkdiv = ssctl = flags = shift = 0;
            busy = false;
            rx.Clear();
            tx.Clear();
            Array.Clear(other, 0, other.Length);
            IRQ.Set(false);
        }

        private readonly SimoraNumicroSys sys;
        private readonly string unit;
        private readonly bool quad;
        private readonly LimitTimer wire, late;
        private readonly Queue<uint> tx = new Queue<uint>(), rx = new Queue<uint>();
        private readonly uint[] other = new uint[32];
        private uint ctl, clkdiv, ssctl, fifoctl, flags, shift;
        private bool busy;
    }

    // The 12-bit ADC: PB0 to PB15 against AVDD (3.3 V), 17 clocks a conversion and EXTSMPT more; single, burst, single-cycle and continuous scan, single
    // ended and differential, both comparators, calibration, triggers from TIMER and PWM. A scan's results come together at its end, each taken at its time.
    // With PTEN the results go to ADPDMA one after the other. Not modelled: the band-gap channel, the STADC pin, noise and errors.
    public class SimoraNumicroAdc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroAdc(IMachine machine, SimoraNumicroSys sys)
        {
            this.sys = sys;
            input = new Antmicro.Renode.Peripherals.Analog.SimoraVolts(machine, 18);      // 16 and 17: PA10 and PA11, inputs of the comparators only
            IRQ = new GPIO();
            work = new LimitTimer(machine.ClockSource, 1000000, this, "simora-numicro-adc", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            work.LimitReached += Done;
            sys.Add(28, Clear);
            sys.Requests[20] = Tuple.Create<IPeripheral, Func<bool>>(this, () => (adcr & 0x200) != 0 && (Mode == Burst ? fifo.Count > 0 : waiting.Count > 0));
            sys.AdcTrigger += source =>
            {
                if((adcr & 0x100) != 0 && (adcr >> 4 & 3) == source && (adcr & 0x800) == 0) { adcr |= 0x800; Start(); }
            };
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }

        public void SetChannelVoltage(int channel, double volts)
        {
            if(volts > sys.Vdd + 0.05 || volts < -0.05) { this.Log(LogLevel.Warning, "Simora: {0} V on {1} is outside 0..AVDD ({2} V)", volts, channel > 15 ? "PA" + (channel - 6) : "PB" + channel, sys.Vdd); }
            input[channel] = volts;
            if(Changed != null) { Changed(); }
        }

        public void SetChannelSignal(int channel, string path)
        {
            input.Follow(channel, path);
            if(Changed != null) { Changed(); }
        }

        public event Action Changed;
        public bool Moves(int channel) { return input.Moves(channel); }
        public double At(int channel)               // a wire from an output of the chip gives its level
        {
            return sys.WiredLevel(channel > 15 ? 0 : 1, channel > 15 ? channel - 6 : channel) ?? input[channel];
        }

        public void Reset() { Clear(); }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 28)) { return 0; }
            if(offset < 0x78)
            {
                var n = offset / 4;
                if(Mode == Burst && n == 0)
                {
                    var oldest = fifo.Count > 0 ? fifo.Dequeue() | 1u << 17 : 0;
                    if(fifo.Count == 0) { overrun = 0; }
                    return oldest;
                }
                var value = data[n] | (valid >> (int)n & 1) << 17 | (overrun >> (int)n & 1) << 16;
                valid &= ~(1u << (int)n);
                overrun &= ~(1u << (int)n);
                return value;
            }
            var full = Mode == Burst && fifo.Count > 0 ? 0x2000FFFFu : valid;
            switch(offset)
            {
            case 0x80: return adcr;
            case 0x84: return cher;
            case 0x88: case 0x8C: return cmpr[offset == 0x88 ? 0 : 1];
            case 0x90: return flags | (adcr >> 11 & 1) << 7 | (full != 0 ? 0x100u : 0) | (overrun != 0 ? 0x10000u : 0) | (uint)Channels().FirstOrDefault() << 27;
            case 0x94: return full;
            case 0x98: return overrun;
            case 0xA0: return extend;
            case 0x100:
                if(sys.ByDma) { Hand(); }
                return current;
            case 0x180: return calibrate;
            case 0x184: return calibrated ? 1u : 0;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 28)) { return; }
            switch(offset)
            {
            case 0x80:
                if((value & 0x130) == 0x100) { this.Log(LogLevel.Error, "Simora: starting the ADC from the STADC pin is not modelled"); }
                value &= ~0x1000u;          // RESET, protected: ADC_Open writes it with the lock on in half of the samples; the calibration goes on without it
                var was = adcr;
                adcr = value;
                if((value & 0x800) == 0) { work.Enabled = false; }
                else if((was & 0x800) == 0) { Start(); }
                break;
            case 0x84: cher = value; break;
            case 0x88: case 0x8C: cmpr[offset == 0x88 ? 0 : 1] = value; matches[offset == 0x88 ? 0 : 1] = 0; break;
            case 0x90: flags &= ~(value & 7); break;
            case 0xA0: extend = value & 0xFF; break;
            case 0x180: calibrate = value; break;
            case 0x184: if((value & 1) != 0) { calibrated = false; } break;
            }
            Update();
        }

        private uint Mode { get { return adcr >> 2 & 3; } }

        private void Hand()                        // the next result for the PDMA
        {
            if(Mode == Burst) { current = fifo.Count > 0 ? fifo.Dequeue() | 1u << 17 : 0; if(fifo.Count == 0) { overrun = 0; } return; }
            if(waiting.Count == 0) { return; }
            var n = waiting.Dequeue();
            current = data[n] | (valid >> n & 1) << 17 | (overrun >> n & 1) << 16;
            valid &= ~(1u << n);
            overrun &= ~(1u << n);
        }

        private IEnumerable<int> Channels()
        {
            var on = Enumerable.Range(0, 30).Where(n => (cher >> n & 1) != 0);
            return Mode >= 2 ? on : on.Take(1);
        }

        private void Start()
        {
            if((adcr & 1) == 0)
            {
                this.Log(LogLevel.Warning, "Simora: the ADC is started without ADEN: nothing is converted");
                sys.Lacks(this, "ADEN");
                return;
            }
            var sel = sys.Reg(0x218) >> 20 & 3;
            var hz = (sel == 0 ? sys.Hxt : sel == 1 ? sys.Pll() : sel == 2 ? sys.Pclk(1) : sys.Hirc) / ((sys.Reg(0x220) >> 16 & 0xFF) + 1);
            if(hz == 0) { this.Log(LogLevel.Error, "Simora: the ADC's clock source is off: nothing is converted"); return; }
            if(hz > 34000000) { this.Log(LogLevel.Warning, "Simora: the ADC runs at {0} Hz, 34 MHz is the most", hz); }
            calibrating = (calibrate & 1) != 0;
            step = 17 + extend;
            var scans = calibrating ? 16 : Channels().Count();       // the manual gives no time for the calibration: 16 conversions, as its figure averages
            if(scans == 0) { return; }
            work.Frequency = hz;
            work.Limit = (ulong)(step * scans);
            work.ResetValue();
            work.Enabled = true;
        }

        private void Done()
        {
            work.Enabled = false;
            if(calibrating)
            {
                calibrated = true;
                calibrate &= ~1u;
                adcr &= ~0x800u;
                Update();
                return;
            }
            var channels = Channels().ToArray();
            for(var i = 0; i < channels.Length; i++)
            {
                input.When = Math.Max(0, input.Now - step * (channels.Length - i) * 1e9 / work.Frequency);
                Take(channels[i], Convert(channels[i]));
            }
            input.When = -1;
            if((adcr & 0x200) == 0 && sys.Listens(20)) { sys.Lacks(this, "PDMA enable ADC_ADCR_PTEN"); }
            if(Mode == Burst) { if(fifo.Count >= 4) { flags |= 1; } }
            else { flags |= 1; }
            if(Mode == 0 || Mode == 2) { adcr &= ~0x800u; }
            else { Start(); }
            Update();
        }

        private uint Convert(int n)
        {
            if(n > 15) { return Code(SimoraNumicroSys.BandGap / sys.Vdd, 4096); }
            if((adcr & 0x400) == 0) { return Code(Volts(n) / sys.Vdd, 4096); }
            n &= ~1;
            var code = Code((Volts(n) - Volts(n + 1)) / sys.Vdd / 2 + 0.5, 4096);
            return (adcr & 1u << 31) != 0 ? (code ^ 0x800) | ((code & 0x800) == 0 ? 0xF000u : 0) : code;
        }

        private double Volts(int n)
        {
            if(sys.HasPin("ADC_CH" + n)) { return input[n]; }
            sys.Lacks(this, "CH" + n);
            return 0;
        }

        private static uint Code(double part, int steps) { return (uint)Math.Max(0, Math.Min(steps - 1, Math.Floor(part * steps + 1e-3))); }

        private void Take(int n, uint code)
        {
            if(Mode == Burst)
            {
                if(fifo.Count >= 8) { overrun = 0x2000FFFF; }
                else { fifo.Enqueue(code); }
            }
            else
            {
                if((valid >> n & 1) != 0) { overrun |= 1u << n; }
                data[n] = code;
                valid |= 1u << n;
                if((adcr & 0x200) != 0 && !waiting.Contains(n)) { waiting.Enqueue(n); }
            }
            for(var i = 0; i < 2; i++)
            {
                var c = cmpr[i];
                if((c & 1) == 0 || (c >> 3 & 0x1F) != n || ((code & 0xFFF) >= (c >> 16 & 0xFFF)) != ((c & 4) != 0)) { continue; }
                if(++matches[i] > (c >> 8 & 0xF)) { flags |= 2u << i; matches[i] = 0; }
            }
        }

        private void Update()
        {
            if((adcr & 0x200) != 0) { sys.Ask(); }
            else { waiting.Clear(); }
            IRQ.Set(((adcr & 2) != 0 && (flags & 1) != 0) || ((cmpr[0] & 2) != 0 && (flags & 2) != 0) || ((cmpr[1] & 2) != 0 && (flags & 4) != 0)
                    || ((calibrate & 2) != 0 && calibrated));
        }

        private void Clear()
        {
            work.Reset();
            work.EventEnabled = true;
            adcr = cher = flags = extend = valid = overrun = current = 0;
            waiting.Clear();
            calibrate = 0x5C;
            calibrated = calibrating = false;
            Array.Clear(cmpr, 0, 2);
            Array.Clear(matches, 0, 2);
            Array.Clear(data, 0, data.Length);
            fifo.Clear();
            IRQ.Set(false);
        }

        private const uint Burst = 1;
        private readonly SimoraNumicroSys sys;
        private readonly Antmicro.Renode.Peripherals.Analog.SimoraVolts input;
        private readonly LimitTimer work;
        private readonly uint[] data = new uint[30], cmpr = new uint[2], matches = new uint[2];
        private readonly Queue<uint> fifo = new Queue<uint>();
        private readonly Queue<int> waiting = new Queue<int>();         // channels whose result the PDMA has not fetched
        private uint adcr, cher, flags, extend, calibrate, valid, overrun, step, current;
        private bool calibrated, calibrating;
    }

    // ACMP0 and ACMP1 (manual 6.26): inputs from the pins, the reference divider (CRV) and the band gap; inverted output, window compare, window latch,
    // the output pin, a timer's capture, interrupt and waking. Typical values without tolerance. Hysteresis is 90 mV (data sheet 8.5.4), half to each
    // side. A voltage from a file or a formula is looked at every 50 us. Left out: the filter's and the comparator's delays (below 3 us), offset, PWM brake.
    public class SimoraNumicroAcmp : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroAcmp(IMachine machine, SimoraNumicroSys sys, SimoraNumicroAdc adc)
        {
            this.machine = machine;
            this.sys = sys;
            this.adc = adc;
            IRQ = new GPIO();
            look = new LimitTimer(machine.ClockSource, 20000, this, "simora-numicro-acmp", 1, Direction.Descending, false, WorkMode.Periodic, true, false, 1);
            look.LimitReached += Compare;
            sys.Add(7, Clear);
            sys.PinsChanged += Compare;
            sys.SupplyChanged += Compare;
            sys.PinChanged += (port, pin) => Compare();
            adc.Changed += () => { Watch(); Compare(); };
            sys.Holds(this, () => (flags & 0x300) != 0);
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }

        public void Reset() { Clear(); }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 7)) { return 0; }
            switch(offset)
            {
            case 0x00: case 0x04: return ctl[offset / 4];
            case 0x08:
                Compare();
                return flags | Bits(output) << 4 | Bits(state) << 12 | (Window ? 0x10000u : 0);
            case 0x0C: return vref;
            case 0x10: return calibration;
            case 0x14: return calibrated;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 7)) { return; }
            switch(offset)
            {
            case 0x00: case 0x04: ctl[offset / 4] = value & 0x7F3FF; break;
            case 0x08: flags &= ~value; break;
            case 0x0C: vref = value & 0x4F; break;
            case 0x10:                                          // the calibration is over at once
                calibration = value & 0x300F0;
                calibrated = (calibrated | (value & 1) | (value & 2) << 3) & ~((value & 1) * 6 | (value & 2) * 48);
                break;
            default: return;
            }
            Watch();
            Compare();
            if(offset < 8 && value != 0) { machine.ScheduleAction(TimeInterval.FromMilliseconds(1), _ => { foreach(var s in missing) { sys.Lacks(this, s); } }); }     // not in the middle of the set-up
        }

        private void Watch() { look.Enabled = Enumerable.Range(0, 2).Any(n => On(n) && (Moves(Plus(n)) || (ctl[n] >> 4 & 3) == 0 && Moves(Minus(n)))); }
        private bool On(int n) { return (ctl[n] & 1) != 0; }
        private bool Window { get { return On(0) && On(1) && state[0] != state[1]; } }       // table 6.26-2
        private static uint Bits(bool[] b) { return (b[0] ? 1u : 0) | (b[1] ? 2u : 0); }

        // The pins as channels of the ADC model, which keeps the board's voltages: PB0 to PB15, then PA10 and PA11
        private int Plus(int n) { var p = (int)(ctl[n] >> 6 & 3); return p == 0 ? 17 - n : p == 1 ? 2 + 2 * n : 10 + p; }
        private static int Minus(int n) { return 3 + 2 * n; }
        private bool Moves(int channel) { return adc.Moves(channel); }

        private double Volts(int n, string input, int channel)
        {
            if(sys.HasPin("ACMP" + n + "_" + input)) { return adc.At(channel); }
            missing.Add("ACMP" + n + "_" + input);
            return 0;
        }

        private double Reference(int n)
        {
            switch(ctl[n] >> 4 & 3)
            {
            case 0: return Volts(n, "N", Minus(n));
            case 1: return sys.Vdd * (1 / 6.0 + (vref & 0xF) / 24.0);             // AVDD or VREF, which the boards tie to it
            case 2: return SimoraNumicroSys.BandGap;
            default: this.Log(LogLevel.Error, "Simora: ACMP_CTL{0} NEGSEL 3 is reserved", n); return 0;
            }
        }

        private void Compare()
        {
            if(busy) { return; }
            busy = true;
            missing.Clear();
            for(var n = 0; n < 2; n++)
            {
                if(!On(n)) { state[n] = false; continue; }
                var side = (ctl[n] & 4) == 0 ? 0 : state[n] ? -0.045 : 0.045;
                state[n] = Volts(n, "P" + (ctl[n] >> 6 & 3), Plus(n)) > Reference(n) + side;
            }
            for(var n = 0; n < 2; n++)
            {
                var high = On(n) && ((ctl[n] & 1u << 18) != 0 ? Window : state[n] != ((ctl[n] & 8) != 0));
                if(On(n) && (ctl[n] & 1u << 17) != 0)
                {
                    if(!sys.HasPin("ACMP" + n + "_WLAT")) { missing.Add("ACMP" + n + "_WLAT"); }
                    if(!sys.InputHigh("ACMP" + n + "_WLAT")) { high = output[n]; }         // the window is shut: the level before stays
                }
                sys.Drive("ACMP" + n + "_O", high);
                if(high == output[n]) { continue; }
                output[n] = high;
                if(On(n)) { Edge(n, high); }
            }
            IRQ.Set(Enumerable.Range(0, 2).Any(n => (ctl[n] & 2) != 0 && (flags >> n & 0x101) != 0));
            busy = false;
        }

        private void Edge(int n, bool high)
        {
            foreach(var t in sys.Timers) { if(t != null) { t.Comparator(n, high); } }
            var polarity = ctl[n] >> 8 & 3;
            if(polarity == 1 && !high || polarity == 2 && high) { return; }
            flags |= 1u << n;
            if(!sys.Down || (ctl[n] & 1u << 16) == 0) { return; }
            flags |= 0x100u << n;
            sys.Wake();
        }

        private void Clear()
        {
            look.Reset();
            look.Limit = 1;
            look.EventEnabled = true;
            look.Enabled = false;
            Array.Clear(ctl, 0, 2);
            Array.Clear(state, 0, 2);
            Array.Clear(output, 0, 2);
            flags = vref = calibration = calibrated = 0;
            IRQ.Set(false);
        }

        private readonly SimoraNumicroSys sys;
        private readonly IMachine machine;
        private readonly SimoraNumicroAdc adc;
        private readonly LimitTimer look;
        private readonly List<string> missing = new List<string>();
        private readonly uint[] ctl = new uint[2];
        private readonly bool[] state = new bool[2], output = new bool[2];
        private uint flags, vref, calibration, calibrated;
        private bool busy;
    }

    // PWM0, PWM1 (three counters, a pair of channels each) and BPWM0, BPWM1 (one counter for six channels). Events and their priority as in the manual,
    // 6.12.5.12; both buffers with period, center and immediate loading; complementary pairs with dead time; mask, polarity, output enable; interrupts, ADC
    // triggers, synchronous start. A counter wakes only for points that something needs: a pin that anything listens to, an interrupt, a trigger, a buffer to
    // load. Capture of the counter at a pin's edges, with reload. The PDMA fetches captures of one channel of a pair. Not modelled: brake, counting timer events.
    public class SimoraNumicroPwm : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroPwm(IMachine machine, SimoraNumicroSys sys, int number, bool basic = false)
        {
            this.machine = machine;
            this.sys = sys;
            this.number = number;
            this.basic = basic;
            unit = (basic ? "BPWM" : "PWM") + number;
            IRQ = new GPIO();
            counters = new Counter[basic ? 1 : 3];
            for(var i = 0; i < counters.Length; i++)
            {
                var c = counters[i] = new Counter { First = 2 * i };
                c.Timer = new LimitTimer(machine.ClockSource, 1, this, "simora-numicro-pwm" + i, 1, Direction.Ascending, false, WorkMode.Periodic, true, false, 1);
                c.Timer.LimitReached += () => Reached(c);
                c.Dead = new LimitTimer(machine.ClockSource, 1, this, "simora-numicro-dead" + i, 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
                c.Dead.LimitReached += () => { c.Dead.Enabled = false; c.Waits = false; Show(c); };
            }
            sys.Add(Bit, Clear);
            sys.ClocksChanged += () => { foreach(var c in counters) { Plan(c); } };
            sys.PinsChanged += () => { foreach(var c in counters) { Show(c); Plan(c); } };
            sys.PinChanged += PinEdge;
            sys.SyncStart += source =>
            {
                if((regs[0x110 / 4] >> 8 & 3) == source) { WriteDoubleWord(0x20, regs[0x20 / 4] | (regs[0x110 / 4] & 0x3F)); }
            };
            for(var k = 0; k < 3 && !basic; k++) { var pair = k; sys.Requests[21 + 3 * number + k] = Tuple.Create<IPeripheral, Func<bool>>(this, () => edges[pair] != 0); }
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }

        public void Reset() { Clear(); }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, Bit)) { return 0; }
            if(offset >= 0x90 && offset < 0xA8)
            {
                var c = Of((int)(offset - 0x90) / 4);
                if(!c.On) { return c.Stands; }
                Sync();
                var t = Now(c);
                return c.Type == 1 ? (uint)(c.Period - t) : c.Type == 2 && t > c.Period ? (uint)(2 * c.Period - t) : (uint)t | (c.Type == 2 ? 1u << 16 : 0);
            }
            if(offset == 0xE8) { Flags(); }
            if(offset >= 0x240 && offset < 0x24C && !basic && sys.ByDma) { Hand((int)(offset - 0x240) / 4); }
            if(offset >= 0x304 && offset < 0x31C) { return (uint)Of((int)(offset - 0x304) / 4).Period; }
            if(offset >= 0x31C && offset < 0x334) { return (uint)compare[(offset - 0x31C) / 4]; }
            return offset < 0x400 ? regs[offset / 4] : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, Bit) || offset >= 0x400) { return; }
            var i = offset / 4;
            if(offset >= 0x70 && offset < 0x7C && !sys.Open) { sys.Lacks(this, "unlock " + unit + "_DTCTL"); return; }
            Sync();
            if(offset == 0xE8) { Flags(); regs[i] &= ~value; Update(); return; }
            if(offset == 0x120) { regs[i] &= ~value; return; }
            if(offset == 0x254) { regs[i] &= ~value; regs[0x208 / 4] &= ~value; Update(); return; }        // CAPIF, with it the overrun in CAPSTS
            if(offset >= 0x208 && offset < 0x23C) { return; }
            if(offset == 0x114) { if((value & 1) != 0) { sys.Together((uint)(number + (basic ? 2 : 0))); } return; }
            if(offset == 0x24)
            {
                foreach(var c in counters.Where(c => (value >> c.First & 1) != 0)) { c.At = 0; c.Stands = 0; c.Timer.Value = 0; Plan(c); }
                return;
            }
            if(offset >= 0x240 && offset < 0x24C && !basic) { return; }
            if(offset == 0x23C && !basic) { for(var k = 0; k < 3; k++) { if((value >> 8 * k & 1) == 0) { edges[k] = 0; begun[k] = false; } } }
            if(offset == 0x10 && value != 0) { this.Log(LogLevel.Error, "Simora: counting timer events ({0}_CLKSRC) is not modelled", unit); }
            if((offset >= 0xC8 && offset < 0xD4 || offset == 0xDC) && value != 0 && !basic) { this.Log(LogLevel.Error, "Simora: the brake function ({0}) is not modelled", unit); }
            regs[i] = value;
            foreach(var c in counters)
            {
                var on = (regs[0x20 / 4] >> c.First & 1) != 0;
                if(on && !c.On) { c.On = true; c.At = 0; c.Timer.Value = 0; Load(c, true); Point(c, 0); }
                else if(!on && c.On) { c.Stands = (uint)Now(c); c.On = c.Timer.Enabled = false; }
                else if(c.On && c.Period == 0 && Reg(0x30, Shared(c)) != 0) { c.At = 0; c.Timer.Value = 0; Load(c, true); Point(c, 0); }
                Immediate(c);
                Show(c);
                Plan(c);
            }
            Update();
        }

        private class Counter
        {
            public int First, Type;           // its first channel; up, down, up and down
            public LimitTimer Timer, Dead;
            public bool On, Level, Waits;     // Level: of the even channel before dead time
            public long At, Period, Done;     // the tick in the cycle where the timer began; PBUF; ticks since the flags were read
            public uint Stands;
        }

        private int Bit { get { return 48 + number + (basic ? 2 : 0); } }
        private Counter Of(int channel) { return counters[basic ? 0 : Math.Min(channel, 5) / 2]; }
        private IEnumerable<int> Channels(Counter c) { return basic ? Enumerable.Range(0, 6) : new[] { c.First, c.First + 1 }; }
        private uint Reg(long offset, int n) { return regs[offset / 4 + n]; }
        private int Shared(Counter c) { return basic ? 0 : c.First; }
        private bool Paired(Counter c) { return !basic && (regs[1] >> 24 + c.First / 2 & 1) != 0; }
        private static long Length(Counter c) { return c.Period == 0 ? 1 : c.Type == 2 ? 2 * c.Period : c.Period + 1; }
        private static long Now(Counter c) { return (c.At + (long)c.Timer.Value) % Length(c); }

        private void Sync()
        {
            if(cpu == null) { cpu = machine.SystemBus.GetCPUs().OfType<Antmicro.Renode.Peripherals.CPU.TranslationCPU>().FirstOrDefault(); }
            if(cpu != null) { cpu.SyncTime(); }
        }

        private void Load(Counter c, bool all)
        {
            if(all)
            {
                c.Period = Reg(0x30, Shared(c)) & 0xFFFF;
                c.Type = (int)(regs[1] >> 2 * c.First & 3);
                c.Timer.Divider = (ulong)(Reg(0x14, c.First / 2) & 0xFFF) + 1;
            }
            foreach(var n in Channels(c)) { if(all || (regs[0] >> n & 1) != 0) { compare[n] = Reg(0x50, n) & 0xFFFF; } }
        }

        private void Immediate(Counter c)
        {
            foreach(var n in Channels(c).Where(n => (regs[0] >> 16 + n & 1) != 0))
            {
                compare[n] = Reg(0x50, n) & 0xFFFF;
                var period = Reg(0x30, Shared(c)) & 0xFFFF;
                if(period == c.Period || !c.On) { continue; }
                var at = Now(c);
                c.Period = period;
                c.At = at % Length(c);
                c.Timer.Value = 0;
            }
        }

        private bool Stale(Counter c)
        {
            return c.Period != (Reg(0x30, Shared(c)) & 0xFFFF) || c.Type != (int)(regs[1] >> 2 * c.First & 3) || c.Timer.Divider != (ulong)(Reg(0x14, c.First / 2) & 0xFFF) + 1
                || Channels(c).Any(n => compare[n] != (Reg(0x50, n) & 0xFFFF));
        }

        private long Up(Counter c, int n) { return c.Type == 0 ? (compare[n] <= c.Period ? compare[n] : -1) : c.Type == 2 && compare[n] < c.Period ? compare[n] : -1; }
        private long Down(Counter c, int n)
        {
            if(c.Type == 1) { return compare[n] <= c.Period ? c.Period - compare[n] : -1; }
            return c.Type == 2 && compare[n] > 0 && compare[n] <= c.Period ? 2 * c.Period - compare[n] : -1;
        }

        // The counter arrives at tick t of its cycle.
        private void Point(Counter c, long t)
        {
            if(c.Period == 0 && c.On && t != 0) { return; }
            bool zero = t == (c.Type == 1 ? c.Period : 0), period = t == (c.Type == 1 ? 0 : c.Period);
            foreach(var n in Channels(c))
            {
                var from = Paired(c) ? c.First : n;                        // a pair: both comparators make the even channel's pulse
                var gen = regs[0xB0 / 4] >> 2 * n;
                var cmp = regs[0xB4 / 4] >> 2 * n;
                bool up = t == Up(c, n), down = t == Down(c, n);
                if(n == from || !Paired(c))
                {
                    if(c.Type != 1 && zero) { Set(from, gen & 3); }
                    if(c.Type != 0 && period) { Set(from, gen >> 16 & 3); }
                }
                if(up) { Set(from, cmp & 3); }
                if(down) { Set(from, cmp >> 16 & 3); }
                if(up) { regs[0xE8 / 4] |= 1u << 16 + n; }
                if(down) { regs[0xE8 / 4] |= 1u << 24 + n; }
                Trigger(n, zero, period, t);
            }
            foreach(var n in Paired(c) ? new[] { c.First } : Channels(c))  // the points above the comparators
            {
                var gen = regs[0xB0 / 4] >> 2 * n;
                if(c.Type == 0 && period) { Set(n, gen >> 16 & 3); }
                if(c.Type == 1 && zero) { Set(n, gen & 3); }
            }
            if(zero) { regs[0xE8 / 4] |= 1u << c.First; }
            if(period) { regs[0xE8 / 4] |= 1u << 8 + c.First; }
            Show(c);
        }

        private void PinEdge(int port, int pin)       // capture: the counter at an edge of the channel's pin
        {
            var on = regs[0x204 / 4] & 0x3F;
            if(on == 0) { return; }
            for(var n = 0; n < 6; n++)
            {
                if((on >> n & 1) == 0) { continue; }
                if(sys.Unset(unit + "_CH" + n, port, pin)) { sys.Lacks(this, unit + "_CH" + n); }
                if(!sys.Carries(unit + "_CH" + n, port, pin)) { continue; }
                if((regs[0x200 / 4] >> n & 1) == 0) { sys.Lacks(this, "CAPINEN"); continue; }
                sys.Sync();
                var c = Of(n);
                var rising = sys.Level(port, pin) != ((regs[0x204 / 4] >> 8 + n & 1) != 0);
                var bit = 1u << n + (rising ? 0 : 8);
                var t = c.On ? Now(c) : c.Stands;
                regs[(rising ? 0x20C : 0x210) / 4 + 2 * n] = (uint)(!c.On ? t : c.Type == 1 ? c.Period - t : c.Type == 2 && t > c.Period ? 2 * c.Period - t : t);
                if((regs[0x254 / 4] & bit) != 0) { regs[0x208 / 4] |= bit; }
                regs[0x254 / 4] |= bit;
                var pdma = regs[0x23C / 4] >> 8 * (n / 2) & 0x1F;
                if(!basic && (pdma & 1) != 0 && (pdma >> 4 & 1) == n % 2 && (pdma & (rising ? 2u : 4u)) != 0 && (begun[n / 2] || (pdma & 6) != 6 || rising == ((pdma & 8) != 0)))
                {
                    begun[n / 2] = true;           // of both edges the one that CAPORD names comes first: Nuvoton's PWM_PDMA_Capture counts on that
                    edges[n / 2] |= rising ? 2u : 4u;
                    sys.Ask();
                }
                if(c.On && (regs[0x204 / 4] >> n + (rising ? 16 : 24) & 1) != 0) { c.At = 0; c.Timer.Value = 0; Load(c, true); Plan(c); }
                Update();
            }
        }

        private void Hand(int pair)                   // PDMACAPn_m: the capture that waits; of two the one that CAPORD names; its flag goes
        {
            if(edges[pair] == 0) { return; }
            var ctl = regs[0x23C / 4] >> 8 * pair;
            var rising = edges[pair] == 6 ? (ctl & 8) != 0 : edges[pair] == 2;
            var n = 2 * pair + (int)(ctl >> 4 & 1);
            regs[0x240 / 4 + pair] = regs[(rising ? 0x20C : 0x210) / 4 + 2 * n];
            edges[pair] &= rising ? 4u : 2u;
            regs[0x254 / 4] &= ~(1u << n + (rising ? 0 : 8));
            Update();
        }

        private readonly bool[] begun = new bool[3];
        private readonly uint[] edges = new uint[3];       // for each pair what the PDMA has yet to fetch: 2 a rising edge, 4 a falling one
        private uint Trigger(int n) { return n < 4 ? regs[0xF8 / 4] >> 8 * n & 0xFF : regs[0xFC / 4] >> 8 * (n - 4) & 0xFF; }

        // ADCTS0 and 1: a channel's selector names a point of its pair, 8 and 9 the odd channel's comparator.
        private void Trigger(int n, bool zero, bool period, long t)
        {
            var sel = Trigger(n);
            if((sel & 0x80) == 0) { return; }
            var k = sel & 0xF;
            var c = Of(n);
            if(k == 0 && zero || k == 1 && period || k == 2 && (zero || period) || k == 3 && t == Up(c, n & ~1) || k == 4 && t == Down(c, n & ~1)
               || k == 8 && t == Up(c, n | 1) || k == 9 && t == Down(c, n | 1))
            {
                regs[0x120 / 4] |= 1u << 16 + n;
                sys.StartAdc(3);
            }
        }

        private void Set(int n, uint action)
        {
            if(action != 0) { output[n] = action == 3 ? !output[n] : action == 2; }
        }

        private void Show(Counter c)
        {
            if(Paired(c) && output[c.First] != c.Level)
            {
                c.Level = output[c.First];
                var dt = Reg(0x70, c.First / 2);
                var hz = Clock();
                if((dt & 0x10000) != 0 && hz != 0)
                {
                    c.Waits = true;
                    c.Dead.Frequency = hz;
                    c.Dead.Divider = (dt & 0x1000000) != 0 ? c.Timer.Divider : 1ul;
                    c.Dead.Limit = (dt & 0xFFF) + 1;
                    c.Dead.ResetValue();
                    c.Dead.Enabled = true;
                }
            }
            foreach(var n in Channels(c))
            {
                var on = Paired(c) ? !c.Waits && output[c.First] == (n % 2 == 0) : output[n];
                if((regs[0xB8 / 4] >> n & 1) != 0) { on = (regs[0xBC / 4] >> n & 1) != 0; }
                on ^= (regs[0xD4 / 4] >> n & 1) != 0;
                sys.Drive(unit + "_CH" + n, on && (regs[0xD8 / 4] >> n & 1) != 0);          // an output that is off floats: low here
            }
        }

        // The next tick that something needs.
        private void Plan(Counter c)
        {
            var hz = Clock();
            if(!c.On || c.Period == 0 || hz == 0) { c.Timer.Enabled = false; return; }
            var length = Length(c);
            var at = Now(c);
            c.At = at;
            var next = long.MaxValue;
            Action<long> want = t => { if(t >= 0) { var d = (t - at + length) % length; next = Math.Min(next, d == 0 ? length : d); } };
            var ints = regs[0xE0 / 4];
            long zero = c.Type == 1 ? c.Period : 0, period = c.Type == 1 ? 0 : c.Period;
            if(Stale(c)) { want(0); if(c.Type == 2) { want(c.Period); } }
            if((ints >> c.First & 1) != 0) { want(zero); }
            if((ints >> 8 + c.First & 1) != 0) { want(period); }
            foreach(var n in Channels(c))
            {
var trigger = ((Trigger(n) | Trigger(n ^ 1)) & 0x80) != 0;
                var pin = sys.Heard(unit + "_CH" + n) || Paired(c) && (sys.Heard(unit + "_CH" + c.First) || sys.Heard(unit + "_CH" + (c.First + 1)));
                var gen = regs[0xB0 / 4] >> 2 * n;
                var cmp = regs[0xB4 / 4] >> 2 * n;
                if(trigger || pin && (gen & 3) != 0) { want(zero); }
                if(trigger || pin && (gen >> 16 & 3) != 0) { want(period); }
                if(trigger || pin && (cmp & 3) != 0 || (ints >> 16 + n & 1) != 0) { want(Up(c, n)); }
                if(trigger || pin && (cmp >> 16 & 3) != 0 || (ints >> 24 + n & 1) != 0) { want(Down(c, n)); }
            }
            if(next == long.MaxValue) { next = length * (1 + (1L << 30) / length); }
            c.Done += (long)c.Timer.Value;
            c.Timer.Enabled = false;
            if(c.Timer.Frequency != hz) { c.Timer.Frequency = hz; }
            c.Timer.Limit = (ulong)next;
            c.Timer.Value = 0;
            c.Timer.Enabled = true;
        }

        private void Reached(Counter c)
        {
            if(!c.On) { return; }
            c.At = (c.At + (long)c.Timer.Limit) % Length(c);
            c.Done += (long)c.Timer.Limit;
            c.Timer.Value = 0;
            if(c.At == 0) { Load(c, true); }
            else if(c.Type == 2 && c.At == c.Period) { Load(c, false); }
            Point(c, c.At);
            Plan(c);
            Update();
        }

        // Points that nothing woke for are told when the flags are read: all of them once a whole cycle went by.
        private void Flags()
        {
            foreach(var c in counters.Where(c => c.On && c.Period > 0))
            {
                Sync();
                if(c.Done + (long)c.Timer.Value < Length(c)) { continue; }
                c.Done = -(long)c.Timer.Value;
                regs[0xE8 / 4] |= 0x101u << c.First;
                foreach(var n in Channels(c)) { regs[0xE8 / 4] |= (Up(c, n) >= 0 ? 1u << 16 + n : 0) | (Down(c, n) >= 0 ? 1u << 24 + n : 0); }
            }
        }

        private ulong Clock()
        {
            return (sys.Reg(0x218) >> (basic ? 8 : 0) + number & 1) == 0 ? sys.Pll() : sys.Pclk(number);
        }

        private void Update() { IRQ.Set((regs[0xE8 / 4] & regs[0xE0 / 4]) != 0 || (regs[0x254 / 4] & regs[0x250 / 4]) != 0); }

        private void Clear()
        {
            Array.Clear(edges, 0, 3);
            Array.Clear(begun, 0, 3);
            Array.Clear(regs, 0, regs.Length);
            Array.Clear(compare, 0, compare.Length);
            Array.Clear(output, 0, output.Length);
            foreach(var c in counters)
            {
                c.Timer.Reset();
                c.Dead.Reset();
                c.Timer.EventEnabled = c.Dead.EventEnabled = true;
                c.On = c.Level = c.Waits = false;
                c.At = c.Period = c.Done = 0;
                c.Type = 0;
                c.Stands = 0;
                Show(c);
            }
            IRQ.Set(false);
        }

        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly int number;
        private readonly bool basic;
        private readonly string unit;
        private readonly Counter[] counters;
        private readonly uint[] regs = new uint[0x100];
        private readonly long[] compare = new long[6];
        private readonly bool[] output = new bool[6];
        private Antmicro.Renode.Peripherals.CPU.TranslationCPU cpu;
    }

    // A unit that Simora does not have yet: it keeps what is written and says once that it is not modelled.
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraNumicroMissing : IDoubleWordPeripheral, IKnownSize
    {
        // part: a chip of the series without this unit (chipdata/numicro/parts.json); else the unit is there, only not modelled
        public SimoraNumicroMissing(IMachine machine, long size, string part = "") { this.machine = machine; this.part = part; Size = size; }

        public long Size { get; private set; }
        public void Reset() { regs.Clear(); }
        public uint ReadDoubleWord(long offset) { uint v; Say(); return regs.TryGetValue(offset, out v) ? v : 0; }
        public void WriteDoubleWord(long offset, uint value) { Say(); if(part == "") { regs[offset] = value; } }

        private void Say()
        {
            if(part != "")
            {
                if(!said) { said = true; this.Log(LogLevel.Error, "chip setup: {0} lacks a place on the {1}", machine.GetLocalName(this), part); }
                return;
            }
            if(!said) { said = true; this.Log(LogLevel.Error, "Simora: {0} of this chip is not modelled yet: it only keeps what is written", machine.GetLocalName(this).ToUpper()); }
        }

        private readonly IMachine machine;
        private readonly string part;
        private readonly Dictionary<long, uint> regs = new Dictionary<long, uint>();
        private bool said;
    }

    // The PDMA (manual 6.6): basic and scatter-gather mode, single and burst, requests of software and of UART, USCI, SPI, QSPI, ADC, PWM capture and timers, fixed priority,
    // time-out of channels 0 and 1, abort and alignment flags. The manual gives no time for a transfer: two clocks of HCLK here, a read and a write.
    // Not there: the I2C's requests.
    public class SimoraNumicroPdma : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroPdma(IMachine machine, SimoraNumicroSys sys, int channels = 9)
        {
            this.machine = machine;
            this.sys = sys;
            count = channels;
            IRQ = new GPIO();
            work = new LimitTimer(machine.ClockSource, 1000000, this, "simora-numicro-pdma", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            work.LimitReached += Serve;
            for(var i = 0; i < 2; i++)
            {
                var n = i;
                late[n] = new LimitTimer(machine.ClockSource, 1000000, this, "simora-numicro-pdma-late" + n, 1, Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
                late[n].LimitReached += () => { lates |= 1u << n; Update(); };
            }
            sys.AhbReset += bits => { if((bits & 4) != 0) { Reset(); } };
            sys.ClocksChanged += () => { Pace(); Kick(); };
            sys.Listens = source => Range().Any(n => On(n) && Source(n) == source && Mode(n) != 0);
            sys.Asked += pulse => { if(pulse >= 0) { Pulse(pulse); } Kick(); };
            Reset();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }

        public void Reset()
        {
            work.Reset();
            work.EventEnabled = true;
            for(var i = 0; i < 2; i++) { late[i].Reset(); late[i].EventEnabled = true; late[i].AutoUpdate = true; late[i].Enabled = false; }
            Array.Clear(regs, 0, regs.Length);
            Array.Clear(at, 0, at.Length);
            Array.Clear(listed, 0, listed.Length);
            regs[0x43C / 4] = 0x20000000;
            regs[0x440 / 4] = 0xFFFFFFFF;
            wanted = pulses = done = aborted = crooked = lates = 0;
            told.Clear();
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.AhbClocked(this, 1)) { return 0; }
            switch(offset)
            {
            case 0x404: case 0x408: case 0x414: return 0;
            case 0x40C: return Range().Where(Asks).Aggregate(0u, (m, n) => m | 1u << n);
            case 0x41C: return (aborted != 0 ? 1u : 0) | (done != 0 ? 2u : 0) | (crooked != 0 ? 4u : 0) | lates << 8;
            case 0x420: return aborted;
            case 0x424: return done;
            case 0x428: return crooked;
            case 0x42C: return Range().Where(n => at[n] > 0 || (Mode(n) != 0 && Asks(n))).Aggregate(0u, (m, n) => m | 1u << n);
            default: return offset < 0x500 ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.AhbClocked(this, 1)) { return; }
            if(offset >= 0x500 || (offset >= 0x90 && offset < 0x400)) { return; }
            if(offset < 0x90)
            {
                var n = (int)offset / 16;
                if(offset % 16 == 12) { value &= 0xFFFF; }
                if(offset % 16 == 0)
                {
                    at[n] = 0;
                    listed[n] = false;
                    if((value & 3) != 0 && n >= count) { sys.Lacks(this, "channel " + n); }
                }
                regs[offset / 4] = value;
                Kick();
                return;
            }
            switch(offset)
            {
            case 0x404: Stop(value); break;                                       // PAUSE takes the channel's enable bit
            case 0x408: wanted |= value & regs[0x400 / 4] & Mask; break;          // a request to a channel that is off is ignored
            case 0x410: regs[offset / 4] |= value & Mask; break;
            case 0x414: regs[0x410 / 4] &= ~value; break;
            case 0x41C: lates &= ~(value >> 8); break;
            case 0x420: aborted &= ~value; break;
            case 0x424: done &= ~value; break;
            case 0x428: crooked &= ~value; break;
            case 0x434:
                for(var n = 0; n < 2; n++) { if((value >> n & 1) == 0) { late[n].Enabled = false; } }
                regs[offset / 4] = value & 3;
                break;
            case 0x460: Stop(value); break;
            default: regs[offset / 4] = value; break;
            }
            if(offset == 0x400) { regs[0x400 / 4] &= Mask; wanted &= value; pulses &= value; }
            Update();
            Kick();
        }

        private uint Mask { get { return (1u << count) - 1; } }
        private IEnumerable<int> Range() { return Enumerable.Range(0, count); }
        private uint Ctl(int n) { return regs[4 * n]; }
        private uint Mode(int n) { return Ctl(n) & 3; }
        private int Source(int n) { return (int)(regs[0x480 / 4 + n / 4] >> 8 * (n % 4) & 0x3F); }
        private bool On(int n) { return (regs[0x400 / 4] >> n & 1) != 0; }

        private bool Line(int source)
        {
            Tuple<IPeripheral, Func<bool>> request;
            return sys.Requests.TryGetValue(source, out request) && request.Item2();
        }

        private bool Asks(int n) { return On(n) && (((wanted | pulses) >> n & 1) != 0 || (Source(n) != 0 && Line(Source(n)))); }

        private void Pulse(int source)
        {
            var heard = false;
            foreach(var n in Range().Where(n => On(n) && Source(n) == source)) { heard = true; if(Mode(n) != 0) { pulses |= 1u << n; } }
            if(!heard && told.Add(source)) { sys.Lacks(this, "a channel for request " + source); }
        }

        private void Stop(uint channels)
        {
            regs[0x400 / 4] &= ~channels;
            wanted &= ~channels;
            pulses &= ~channels;
            foreach(var n in Range().Where(n => (channels >> n & 1) != 0)) { at[n] = 0; listed[n] = false; }
        }

        private int Next()                        // fixed priority before the others, the higher channel first (table 6.6-1)
        {
            return Range().Where(n => Mode(n) != 0 && Asks(n)).OrderByDescending(n => (int)(regs[0x410 / 4] >> n & 1) * 16 + n).DefaultIfEmpty(-1).First();
        }

        private void Kick()
        {
            foreach(var n in Range().Where(n => (wanted >> n & 1) != 0 && Mode(n) == 0)) { wanted &= ~(1u << n); sys.Lacks(this, "OPMODE of channel " + n); }
            foreach(var r in sys.Requests) { if(!told.Contains(r.Key) && !Range().Any(n => Source(n) == r.Key) && r.Value.Item2()) { Unheard(r.Key); } }
            if(work.Enabled || sys.Down) { return; }
            var next = Next();
            if(next < 0) { return; }
            var hz = sys.Hclk();
            if(hz == 0) { return; }
            work.Frequency = hz;
            work.Limit = 2 * Math.Min(Burst(next), (Ctl(next) >> 16) + 1);
            work.ResetValue();
            work.Enabled = true;
        }

        private void Unheard(int source)          // a unit asks and no channel is told to listen; the firmware may be about to do so
        {
            told.Add(source);
            machine.ScheduleAction(TimeInterval.FromMilliseconds(1), _ => { if(Line(source) && sys.AhbClocked(this, 1) && !Range().Any(n => Source(n) == source)) { sys.Lacks(this, "a channel for request " + source); } });
        }

        private uint Burst(int n) { return (Ctl(n) & 4) != 0 ? 1 : 128u >> (int)(Ctl(n) >> 4 & 7); }

        private void Serve()                      // one transfer, or one burst
        {
            work.Enabled = false;
            var n = Next();
            if(n < 0 || sys.Down) { return; }
            var bit = 1u << n;
            var hardware = (wanted & bit) == 0;
            if(n < 2 && hardware) { Heard(n); }
            pulses &= ~bit;
            if(Mode(n) == 2 && !listed[n]) { Fetch(n); }           // the first entry only points to the next one
            if(Mode(n) != 0)
            {
                if(at[n] == 0 && !Allowed(n)) { Stop(bit); Update(); Kick(); return; }
                if((Ctl(n) & 4) == 0 && hardware) { sys.Lacks(this, "TXTYPE single of channel " + n); }
                for(var k = Burst(n); k > 0 && Mode(n) != 0; k--)
                {
                    Move(n);
                    if(Ctl(n) >> 16 != 0) { regs[4 * n] -= 0x10000; at[n]++; continue; }
                    at[n] = 0;
                    if((Ctl(n) & 0x80) == 0 || !listed[n]) { done |= bit; }          // TBINTDIS counts in a list only
                    if(Mode(n) == 2) { Fetch(n); break; }
                    regs[4 * n] &= ~3u;
                    listed[n] = false;
                }
            }
            if((Ctl(n) & 4) != 0 || Mode(n) == 0) { wanted &= ~bit; }                // one request a transfer; a burst channel needs one for all
            Update();
            Kick();
        }

        private void Fetch(int n)
        {
            var from = (regs[0x43C / 4] & 0xFFFF0000) + (regs[4 * n + 3] & 0xFFFC);
            for(var i = 0; i < 4; i++) { regs[4 * n + i] = machine.SystemBus.ReadDoubleWord(from + (ulong)(4 * i)); }
            regs[4 * n + 3] = regs[4 * n + 3] & 0xFFFF | from << 16;
            regs[0x100 / 4 + n] = from;
            listed[n] = true;
            at[n] = 0;
        }

        private bool Allowed(int n)
        {
            var width = 1u << (int)(Ctl(n) >> 12 & 3);
            var last = (Ctl(n) >> 16) * width;
            uint from = regs[4 * n + 1], to = regs[4 * n + 2];
            if(from % width != 0 || to % width != 0)
            {
                crooked |= 1u << n;
                sys.Lacks(this, "an aligned address for channel " + n);
                return false;
            }
            var ends = new[] { from, from + ((Ctl(n) >> 8 & 3) == 3 ? 0 : last), to, to + ((Ctl(n) >> 10 & 3) == 3 ? 0 : last) };
            if(ends.All(a => machine.SystemBus.WhatIsAt(a) != null) && to >= 0x20000000) { return true; }
            aborted |= 1u << n;
            this.Log(LogLevel.Error, "Simora: PDMA channel {0} aborts: nothing to read at 0x{1:X} to 0x{2:X} or to write at 0x{3:X} to 0x{4:X}", n, ends[0], ends[1], ends[2], ends[3]);
            return false;
        }

        private void Move(int n)
        {
            var width = 1u << (int)(Ctl(n) >> 12 & 3);
            var from = regs[4 * n + 1] + ((Ctl(n) >> 8 & 3) == 3 ? 0 : at[n] * width);
            var to = regs[4 * n + 2] + ((Ctl(n) >> 10 & 3) == 3 ? 0 : at[n] * width);
            var bus = machine.SystemBus;
            sys.ByDma = true;
            uint value = from >= 0x40000000 ? bus.ReadDoubleWord(from & ~3u) >> 8 * (int)(from & 3) : width == 1 ? bus.ReadByte(from) : width == 2 ? bus.ReadWord(from) : bus.ReadDoubleWord(from);
            if(to < 0x40000000)
            {
                if(width == 1) { bus.WriteByte(to, (byte)value); }
                else if(width == 2) { bus.WriteWord(to, (ushort)value); }
                else { bus.WriteDoubleWord(to, value); }
            }
            else
            {
                var mask = width == 4 ? 0xFFFFFFFF : (1u << 8 * (int)width) - 1;
                var shift = 8 * (int)(to & 3);
                var rest = to >> 12 == 0x40004 && width < 4 ? bus.ReadDoubleWord(to & ~3u) & ~(mask << shift) : 0;       // a port keeps its other pins
                bus.WriteDoubleWord(to & ~3u, rest | (value & mask) << shift);
            }
            sys.ByDma = false;
        }

        private void Heard(int n)                 // a request of a unit starts the time-out's counter again
        {
            if((regs[0x434 / 4] >> n & 1) == 0) { return; }
            Pace();
            late[n].Limit = Math.Max(1, regs[0x440 / 4] >> 16 * n & 0xFFFF);
            late[n].Value = 0;
            late[n].Enabled = !sys.Down;
        }

        private void Pace()
        {
            for(var n = 0; n < 2; n++)
            {
                var hz = sys.Hclk() >> (int)(8 + (regs[0x430 / 4] >> 4 * n & 7));
                if(sys.Down) { late[n].Enabled = false; late[n].Value = 0; }
                if(hz != 0 && late[n].Frequency != hz) { late[n].Frequency = hz; }
            }
        }

        private void Update() { IRQ.Set((((done | aborted | crooked) & regs[0x418 / 4]) != 0 || (lates & regs[0x438 / 4]) != 0) && !sys.Down); }

        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly int count;
        private readonly LimitTimer work;
        private readonly LimitTimer[] late = new LimitTimer[2];
        private readonly uint[] regs = new uint[0x500 / 4], at = new uint[9];       // at: transfers of the table that are done
        private readonly bool[] listed = new bool[9];                              // the table came from memory
        private readonly HashSet<int> told = new HashSet<int>();
        private uint wanted, pulses, done, aborted, crooked, lates;
    }

    // Simora: the flash controller (FMC), the CRC unit and the divider of Nuvoton's M031/M032 by the Technical Reference Manual Rev 2.02,
    // chapters 6.4, 6.23 and 6.24; times by the data sheet, 8.7. 
    //
    // FMC: read, page and bank erase, program (32 and 64 bits, multi-word), checksum, all-one, IDs, DFBA and CBS from the user configuration. Programming only turns ones
    // into zeros; a word that was not erased is told and sets PGFF. An operation without its enable bit (APUEN, LDUEN, CFGUEN, SPUEN) or outside the memory sets ISPFF.
    // Time: 20 ms a page, 60 us a word (or pair of words), in which the CPU stands still unless it runs from RAM. A bank erase takes a page's time (the data sheet gives none);
    // reading, checksum and all-one take none. Not there: booting from LDROM, the vector page remap, the address model of two banks, SPROM's security, the interrupt of G and I parts.
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraNumicroFmc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroFmc(IMachine machine, SimoraNumicroSys sys, MappedMemory aprom, MappedMemory ldrom, MappedMemory sprom, MappedMemory config,
                                uint apromSize, uint ldromSize, uint spromSize, uint pageSize)
        {
            this.machine = machine;
            this.sys = sys;
            this.pageSize = pageSize;
            areas = new[] { new Area(aprom, 0, apromSize, 1u << 3, "APUEN"), new Area(ldrom, 0x100000, ldromSize, 1u << 5, "LDUEN"),
                            new Area(sprom, 0x200000, spromSize, 1u << 2, "SPUEN"), new Area(config, 0x300000, 12, 1u << 4, "CFGUEN") };
            foreach(var a in areas) { a.Memory.WriteBytes(0, Enumerable.Repeat((byte)0xFF, (int)a.Memory.Size).ToArray()); }   // delivered erased
            config.WriteDoubleWord(8, 0xFFFFFF5A);
            Reset();
        }

        public long Size { get { return 0x1000; } }

        public void Reset()
        {
            turn++;
            Resume();
            ctl = addr = cmd = status = checksum = allOne = mpStatus = mpAddr = ftctl = 0;
            Array.Clear(data, 0, data.Length);
            started = running = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(!Ready()) { return 0; }
            switch(offset)
            {
            case 0x00: return ctl | (status & Fail);
            case 0x04: return addr;
            case 0x08: case 0x80: return data[0];
            case 0x0C: return cmd;
            case 0x10: return running ? 1u : 0;
            case 0x14: return config1;
            case 0x18: return ftctl;
            case 0x40: return status | (config0 >> 6 & 3) << 1 | (running ? 1u : 0);
            case 0x84: case 0x88: case 0x8C: return data[(offset - 0x80) / 4];
            case 0xC0: return mpStatus | (running && cmd == 0x27 ? 1u : 0) | (status & Fail) >> 4;
            case 0xC4: return mpAddr;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!Ready()) { return; }
            switch(offset)
            {
            case 0x00:
                if(!Open("FMC_ISPCTL")) { return; }
                if((value & Fail) != 0) { status &= ~Fail; }
                ctl = value & 0x0100003F;
                return;
            case 0x04: addr = value; return;
            case 0x08: case 0x80: Data(0, value); return;
            case 0x0C: cmd = value & 0x7F; return;
            case 0x10:
                if((value & 1) != 0 && Open("FMC_ISPTRG") && !running) { Go(); }
                return;
            case 0x18: if(Open("FMC_FTCTL")) { ftctl = value & 0x70; } return;       // CACHEINV is done at once
            case 0x40: status &= ~(value & (AllOnes | Fail | Done)); return;
            case 0x84: case 0x88: case 0x8C: Data((int)(offset - 0x80) / 4, value); return;
            }
        }

        private void Data(int n, uint value)
        {
            data[n] = value;
            mpStatus |= 1u << 4 + n;
        }

        private bool Open(string register)
        {
            if(sys.Open) { return true; }
            this.Log(LogLevel.Error, "Simora: write to the protected register {0} while SYS_REGLCTL is locked: ignored", register);
            sys.Lacks(this, "unlock " + register);
            return false;
        }

        private bool Ready()
        {
            if(!started)                 // the user configuration, as it is when the chip starts
            {
                started = true;
                config0 = areas[3].Memory.ReadDoubleWord(0);
                config1 = (config0 & 1) == 0 ? areas[3].Memory.ReadDoubleWord(4) & 0xFFFFF : 0xFFFFFFFF;
                if((config0 >> 7 & 1) == 0) { this.Log(LogLevel.Error, "Simora: CONFIG0 asks for a start from LDROM, which is not modelled: the APROM runs"); }
            }
            return sys.AhbClocked(this, 2);
        }

        private Area Where(uint size)       // the memory that ISPADDR is in, null outside
        {
            return areas.FirstOrDefault(a => addr >= a.Base && addr + size <= a.Base + a.Size);
        }

        private void Refuse(string why)
        {
            status |= Fail | Done;
            this.Log(LogLevel.Warning, "Simora: ISP command 0x{0:X2} at 0x{1:X8} refused: {2}", cmd, addr, why);
        }

        private bool May(Area area)
        {
            if(area == null) { Refuse("no such flash address"); return false; }
            if((ctl & area.Enable) != 0 || (area == areas[0] && addr >= config1)) { return true; }     // the data flash needs no APUEN (Nuvoton's FMC_RW)
            Refuse(area.Bit + " is not set");
            sys.Lacks(this, area.Bit);
            return false;
        }

        private void Go()
        {
            if((ctl & 1) == 0)
            {
                Refuse("ISPEN is not set");
                sys.Lacks(this, "ISPEN");
                return;
            }
            status &= ~Done;
            Area area;
            switch(cmd)
            {
            case 0x00: case 0x40:
                area = Where(cmd == 0 ? 4u : 8u);
                if(area == null || addr % (cmd == 0 ? 4 : 8) != 0) { Refuse("no such flash address"); return; }
                data[0] = area.Memory.ReadDoubleWord(addr - area.Base);
                if(cmd == 0x40) { data[1] = area.Memory.ReadDoubleWord(addr - area.Base + 4); }
                break;
            case 0x04: data[0] = addr == 0x70 ? (uint)(SimoraNumicroSys.BandGap / 3.072 * 4096) : addr % 4 == 0 && addr < 0x20 ? 0x53494D00u + addr / 4 : 0; break;     // made-up IDs ("SIM", the word's number)
            case 0x0B: data[0] = 0xDA; status &= ~Mismatch; break;
            case 0x0C: data[0] = sys.ReadDoubleWord(0); break;
            case 0x0D: data[0] = checksum; break;
            case 0x08: data[0] = allOne; break;
            case 0x21:
                area = Where(4);
                if(!May(area)) { return; }
                if(addr % 4 != 0) { Refuse("not a word's address"); return; }
                Program(area, addr, data[0]);
                Busy(WordUs);
                return;
            case 0x61:
                area = Where(8);
                if(!May(area)) { return; }
                if(addr % 8 != 0) { Refuse("not the address of a pair of words"); return; }
                Program(area, addr, data[0]);
                Program(area, addr + 4, data[1]);
                Busy(WordUs);
                return;
            case 0x27:
                if(!May(Where(8))) { return; }
                if(addr % 8 != 0) { Refuse("not the address of a pair of words"); return; }
                mpAddr = addr;
                mpStatus = 0xF0;
                Busy(WordUs);
                return;
            case 0x22: case 0x23:
                area = Where(4);
                if(!May(area)) { return; }
                if(cmd == 0x23 && area != areas[0]) { Refuse("only a bank of the APROM can be erased"); return; }
                if(area == areas[2] && data[0] != 0x0055AA03) { Refuse("the SPROM asks for 0x0055AA03 in ISPDAT"); return; }
                if(area != areas[3] && addr % pageSize != 0) { Refuse("not a page's address"); return; }
                Erase(area, cmd == 0x23 ? addr & ~0x3FFFFu : addr, cmd == 0x23 ? Math.Min(0x40000u, area.Size) : Math.Min(pageSize, area.Size));
                status &= ~Mismatch;
                Busy(PageUs);
                return;
            case 0x28: case 0x2D:
                area = Where(Math.Max(4, data[0]));
                checksum = allOne = 0;
                if(area == null || data[0] == 0 || addr % 512 != 0 || data[0] % 512 != 0) { Refuse("address or size is not whole blocks of 512 bytes in the flash"); return; }
                var bytes = area.Memory.ReadBytes(addr - area.Base, (int)data[0]);
                if(cmd == 0x2D) { checksum = ~Reverse(bytes.Aggregate(0xFFFFFFFFu, (c, b) => SimoraNumicroCrc.Step(c, (byte)(Reverse(b) >> 24), 0x04C11DB7, 32))); break; }
                var blank = bytes.All(b => b == 0xFF);
                allOne = blank ? 0xA11FFFFFu : 0xA1100000u;
                status = blank ? status | AllOnes : status & ~AllOnes;
                break;
            default:
                this.Log(LogLevel.Error, "Simora: ISP command 0x{0:X2} is not modelled", cmd);
                Refuse(cmd == 0x2C || cmd == 0x2E ? "not modelled" : "no such command");
                return;
            }
            status |= Done;
        }

        private void Program(Area area, uint at, uint value)
        {
            var old = area.Memory.ReadDoubleWord(at - area.Base);
            area.Memory.WriteDoubleWord(at - area.Base, old & value);
            if((old & value) == value) { return; }
            status |= Mismatch;
            this.Log(LogLevel.Error, "Simora: 0x{0:X8} was programmed at 0x{1:X8} over 0x{2:X8}, which was not erased: it holds 0x{3:X8} now", value, at, old, old & value);
            sys.Lacks(this, string.Format("an erased word at 0x{0:X}", at));
        }

        private void Erase(Area area, uint at, uint size)
        {
            area.Memory.WriteBytes(at - area.Base, Enumerable.Repeat((byte)0xFF, (int)size).ToArray());
            if(area == areas[3]) { area.Memory.WriteDoubleWord(8, 0xFFFFFF5A); }     // CONFIG2: an erase leaves the chip unlocked
            this.Log(LogLevel.Info, "flash erase 0x{0:X8} 0x{1:X}", at, size);   // counted by simora/flashwear.py
            IDoubleWordPeripheral keep;
            if(machine.TryGetByName("sysbus.flashKeep", out keep))   // a power cut is waiting for an erase (FlashKeep.cs)
            {
                keep.WriteDoubleWord(0, size);
                keep.WriteDoubleWord(4, at);
            }
        }

        private void Busy(ulong us)
        {
            running = true;
            After(us);
            var cpu = machine.SystemBus.GetCPUs().OfType<TranslationCPU>().FirstOrDefault();
            if(cpu != null && cpu.PC.RawValue < 0x20000000 && !cpu.IsHalted)   // it fetches from the flash, which is busy
            {
                stalled = cpu;
                cpu.IsHalted = true;
            }
        }

        private void After(ulong us)
        {
            var mine = ++turn;                                   // a reset in between makes it void
            machine.ScheduleAction(TimeInterval.FromMicroseconds(us), _ => { if(mine == turn) { Finished(); } });
        }

        private void Finished()
        {
            if(cmd == 0x27)                                      // a pair is in; the next one, if it came in time
            {
                var area = areas.FirstOrDefault(a => mpAddr >= a.Base && mpAddr + 8 <= a.Base + a.Size);
                var pair = (int)(mpAddr >> 2 & 2);
                if(area != null)
                {
                    Program(area, mpAddr, data[pair]);
                    Program(area, mpAddr + 4, data[pair + 1]);
                }
                mpStatus &= ~(3u << 4 + pair);
                var next = mpAddr + 8;
                if(area != null && next % 256 != 0 && (mpStatus >> 4 + (pair ^ 2) & 3) == 3)
                {
                    mpAddr = next;
                    After(WordUs);
                    return;
                }
            }
            running = false;
            status |= Done;
            Resume();
        }

        private void Resume()
        {
            if(stalled != null)
            {
                stalled.IsHalted = false;
                stalled = null;
            }
        }

        private static uint Reverse(uint v)
        {
            var r = 0u;
            for(var i = 0; i < 32; i++) { r = r << 1 | (v >> i & 1); }
            return r;
        }

        private class Area
        {
            public Area(MappedMemory memory, uint at, uint size, uint enable, string bit) { Memory = memory; Base = at; Size = size; Enable = enable; Bit = bit; }
            public readonly MappedMemory Memory;
            public readonly uint Base, Size, Enable;
            public readonly string Bit;
        }

        private const uint Fail = 1u << 6, Mismatch = 1u << 5, AllOnes = 1u << 7, Done = 1u << 8;
        private const ulong WordUs = 60, PageUs = 20000;      // data sheet 8.7, typical
        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly Area[] areas;
        private readonly uint pageSize;
        private readonly uint[] data = new uint[4];
        private TranslationCPU stalled;
        private uint ctl, addr, cmd, status, checksum, allOne, mpStatus, mpAddr, ftctl, config0, config1;
        private bool started, running;
        private int turn;
    }

    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraNumicroCrc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroCrc(SimoraNumicroSys sys)
        {
            this.sys = sys;
            sys.AhbReset += bits => { if((bits & 1u << 7) != 0) { Reset(); } };
        }

        public long Size { get { return 0x1000; } }
        public void Reset() { ctl = 0x20000000; dat = 0; seed = 0xFFFFFFFF; crc = 0xFFFFFFFF; }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.AhbClocked(this, 7)) { return 0; }
            return offset == 0 ? ctl : offset == 4 ? dat : offset == 8 ? seed : offset == 12 ? Checksum() : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.AhbClocked(this, 7)) { return; }
            if(offset == 0)
            {
                ctl = value & ~2u;
                if((value & 2) != 0) { crc = seed & Mask; }      // CHKSINIT clears itself
            }
            else if(offset == 8) { seed = value; }
            else if(offset == 4)
            {
                dat = value;
                if((ctl & 1) == 0) { return; }
                var length = ctl >> 28 & 3;
                for(var i = 0; i < (length == 0 ? 1 : length == 1 ? 2 : 4); i++)       // the low byte first
                {
                    var b = (byte)(value >> 8 * i);
                    if((ctl & 1u << 26) != 0) { b = (byte)~b; }
                    if((ctl & 1u << 24) != 0) { b = (byte)Reverse(b, 8); }
                    crc = Step(crc, b, Poly, Width);
                }
            }
        }

        public static uint Step(uint crc, byte value, uint poly, int width)
        {
            for(var i = 7; i >= 0; i--)
            {
                var top = (crc >> width - 1 & 1) ^ (uint)(value >> i & 1);
                crc = (crc << 1) ^ (top != 0 ? poly : 0);
            }
            return width == 32 ? crc : crc & (1u << width) - 1;
        }

        private uint Checksum()
        {
            var v = (ctl & 1u << 25) != 0 ? Reverse(crc, Width) : crc;
            return (ctl & 1u << 27) != 0 ? ~v & Mask : v;
        }

        private static uint Reverse(uint v, int bits)
        {
            var r = 0u;
            for(var i = 0; i < bits; i++) { r = r << 1 | (v >> i & 1); }
            return r;
        }

        private int Width { get { return ctl >> 30 == 1 ? 8 : ctl >> 30 == 3 ? 32 : 16; } }
        private uint Mask { get { return Width == 32 ? 0xFFFFFFFF : (1u << Width) - 1; } }
        private uint Poly { get { return new uint[] { 0x1021, 0x07, 0x8005, 0x04C11DB7 }[ctl >> 30]; } }
        private readonly SimoraNumicroSys sys;
        private uint ctl = 0x20000000, dat, seed = 0xFFFFFFFF, crc = 0xFFFFFFFF;
    }

    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraNumicroHdiv : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroHdiv(SimoraNumicroSys sys)
        {
            this.sys = sys;
            sys.AhbReset += bits => { if((bits & 1u << 4) != 0) { Reset(); } };
        }

        public long Size { get { return 0x1000; } }
        public void Reset() { regs[0] = regs[2] = regs[3] = 0; regs[1] = 0xFFFF; regs[4] = 1; }

        public uint ReadDoubleWord(long offset) { return sys.AhbClocked(this, 4) && offset < 0x14 ? regs[offset / 4] : 0; }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.AhbClocked(this, 4) || offset >= 0x10) { return; }
            regs[offset / 4] = offset == 4 ? value & 0xFFFF : value;
            if(offset != 4) { return; }
            long x = (int)regs[0], y = (short)value;
            regs[4] = y == 0 ? 3u : 1u;
            if(y == 0) { this.Log(LogLevel.Warning, "Simora: division by zero"); return; }
            regs[2] = (uint)(x / y);
            regs[3] = (uint)(x % y);
        }

        private readonly SimoraNumicroSys sys;
        private readonly uint[] regs = { 0, 0xFFFF, 0, 0, 1 };
    }
}
