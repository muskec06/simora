// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the first units of a Nuvoton NuMicro M031/M032 for Renode, which has no model of the family: SYS with CLK (write lock, clock
// tree, pin functions, resets), GPIO, UART, TIMER, WDT. Written from the register descriptions of Nuvoton's M031 package (Apache-2.0;
// no code of it is here); reset values and formulas: M031/M032 Technical Reference Manual, Rev 2.02. simora/numicro.py makes the platform; renode.py loads this file with `include @Numicro.cs`.
//
// Strict, as the chip: a write to a protected register while SYS_REGLCTL is locked is ignored; a unit whose clock is off (APBCLK) reads 0
// and ignores writes; a UART reaches the outside only through pins whose function (GPx_MFP) is its TXD or RXD. What is missing is said
// once, as "chip setup: <unit> lacks <what>" (renode.py setup_faults). `Strict false` (lenient board): clock and pins are not asked.
// Oscillators and the PLL are stable at once. Not modelled: power-down, brown-out, NMI, HIRC trim, clock fail detection, timer capture,
// event counting, UART flow control, IrDA, RS-485, single wire, auto baud, wake-up. Those that are asked for say so in the log.
using System;
using System.Collections.Generic;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.IRQControllers;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraNumicroSys : IDoubleWordPeripheral, IKnownSize
    {
        // pins: "UART0_TXD=B13:6,D3:9;UART0_RXD=..." every pin a signal can be on, with its number in GPx_MFP
        public SimoraNumicroSys(IMachine machine, NVIC nvic, string pins, ulong hxt = 32000000, bool pll = true, ulong maxHz = 48000000)
        {
            this.machine = machine;
            this.nvic = nvic;
            this.hxt = hxt;
            this.hasPll = pll;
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
        public event Action ClocksChanged;

        public void Attach()     // the platform is complete: a software reset (AIRCR) and the SysTick clock are seen at the NVIC
        {
            machine.SystemBus.SetHookBeforePeripheralWrite<uint>(nvic, (v, off) =>
            {
                if(off == 0xD0C && v >> 16 == 0x05FA && (v & 4) != 0) { resets |= SystemReset; }
                if(off == 0x10 && ((v & 4) != 0) != coreSysTick) { coreSysTick = (v & 4) != 0; SysTick(); }
                return v;
            });
            Tell();
        }

        public void Reset()
        {
            Clear();
            Tell();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x004: return resets;
            case 0x100: return open ? 1u : 0u;
            case 0x250: return Status();
            default: return regs[offset / 4];
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var i = offset / 4;
            uint locked;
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
            case 0x000: case 0x250: return;                         // PDID, STATUS
            case 0x004: resets &= ~value; return;
            case 0x008:
                if((value & 1) != 0) { Restart(PowerOnFlag); }      // CHIPRST
                else if((value & 2) != 0) { Restart(CpuReset); }    // CPURST: here the whole chip restarts
                return;
            case 0x00C: case 0x010:                                 // IPRST1, IPRST2
                regs[i] = value;
                foreach(var u in units.Where(u => u.Key / 32 == (offset - 0xC) / 4 && (value >> u.Key % 32 & 1) != 0).SelectMany(u => u.Value).ToArray()) { u(); }
                return;
            }
            var was = regs[i];
            regs[i] = value;
            if(offset == 0x200 && (value & 0x80) != 0) { this.Log(LogLevel.Warning, "Simora: power-down (CLK_PWRCTL PDEN) is not modelled: the chip only idles"); }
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

        public bool HasPin(string signal)
        {
            return !Strict || Where(signal) != null;
        }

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
            machine.RequestReset();
        }

        public bool Open { get { return open; } }
        public uint Reg(long offset) { return regs[offset / 4]; }
        public ulong Hxt { get { return (regs[0x200 / 4] & 1) != 0 ? hxt : 0; } }
        public ulong Lxt { get { return (regs[0x200 / 4] & 2) != 0 ? 32768UL : 0; } }
        public ulong Hirc { get { return (regs[0x200 / 4] & 4) != 0 ? 48000000UL : 0; } }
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

        public string Report() { return string.Format("{0} {1} {2} {3} {4}", Hclk(), Pclk(0), Pclk(1), Crystal() ? 1 : 0, hxt); }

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
            var handler = ClocksChanged;
            if(handler != null) { handler(); }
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
            open = switchFailed = false;
            coreSysTick = true;
            key = 0;
        }

        private const uint PowerOnFlag = 1, PowerOn = 0x43, SystemReset = 0x20, CpuReset = 0x80;
        public const uint WatchdogReset = 4;

        private static readonly Dictionary<long, uint> Protected = new Dictionary<long, uint>
        {
            { 0x008, 0xFFFFFFFF }, { 0x018, 0xFFFFFFFF }, { 0x024, 0xFFFFFFFF }, { 0x078, 0xFFFFFFFF }, { 0x1EC, 0xFFFFFFFF },
            { 0x200, 0x067020BF }, { 0x208, 1 }, { 0x210, 0x13F }, { 0x214, 0xF }, { 0x240, 0xFFFFFFFF }, { 0x280, 0xFFFFFFFF },
        };

        private readonly IMachine machine;
        private readonly NVIC nvic;
        private readonly ulong hxt, maxHz;
        private readonly bool hasPll;
        private readonly uint[] regs = new uint[0x100];
        private readonly Dictionary<string, Tuple<int, int, uint>[]> signals = new Dictionary<string, Tuple<int, int, uint>[]>();
        private readonly Dictionary<int, List<Action>> units = new Dictionary<int, List<Action>>();
        private readonly SimoraNumicroGpio[] ports = new SimoraNumicroGpio[8];
        private readonly HashSet<string> said = new HashSet<string>();
        private uint resets;
        private int key;
        private bool open, switchFailed, coreSysTick, first = true;
    }

    // A port. Modes: input, push-pull, open drain, quasi-bidirectional. The connections carry what the pin puts on the line (DOUT, or the unit
    // that has the pin); OnGPIO is the outside. An open-drain or quasi-bidirectional pin that nothing outside drives reads what DOUT says
    // (its pull-up; for open drain the board's).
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
            known |= 1u << number;
            outside = value ? outside | 1u << number : outside & ~(1u << number);
            Refresh(1u << number, true);
        }

        public bool Line(int n)       // as the firmware reads it
        {
            if((dinoff >> 16 + n & 1) != 0) { return false; }
            var ext = (outside >> n & 1) != 0;
            var set = (known >> n & 1) != 0;
            switch(sys.Function(port, n) == 0 ? mode >> 2 * n & 3 : 0)
            {
            case 0: return ext;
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

        private void Refresh(uint which, bool edges)
        {
            for(var n = 0; n < 16; n++)
            {
                if((which >> n & 1) == 0) { continue; }
                if(sys.Function(port, n) == 0) { Connections[n].Set((mode >> 2 * n & 3) != 0 && (dout >> n & 1) != 0); }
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
            if((dben >> n & 1) == 0) { Edge(n, level); return; }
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
        private uint mode, dinoff, dout, mask, dben, type, inten, src, outside, known, last, steady;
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

    // UART0 to UART7: 16 bytes of FIFO each way, every byte takes its time on the wire at the rate that BAUD and the unit's clock give.
    public class SimoraNumicroUart : UARTBase, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroUart(IMachine machine, SimoraNumicroSys sys, int number) : base(machine)
        {
            this.sys = sys;
            this.number = number;
            IRQ = new GPIO();
            tx = Clock(machine, "simora-numicro-tx", Sent);
            rx = Clock(machine, "simora-numicro-rx", Arrived);
            quiet = Clock(machine, "simora-numicro-rxto", () => { quiet.Enabled = false; if(fifo.Count > 0) { timeout = true; Update(); } });
            sys.Add(16 + number, Clear);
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
            Clear();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 16 + number)) { return 0; }
            switch(offset)
            {
            case 0x00:
                timeout = false;
                var value = fifo.Count > 0 ? fifo.Dequeue() : (byte)0;
                Update();
                return value;
            case 0x04: return inten;
            case 0x08: return control;
            case 0x0C: return line;
            case 0x18:
                return errors | (uint)(fifo.Count & 15) << 8 | (fifo.Count == 0 ? 1u << 14 : 0) | (fifo.Count == 16 ? 1u << 15 : 0) | (uint)(send.Count & 15) << 16
                     | (send.Count == 0 ? 1u << 22 : 0) | (send.Count == 16 ? 1u << 23 : 0) | (send.Count == 0 && !sending ? 1u << 28 : 0) | (rx.Enabled ? 0 : 1u << 29)
                     | ((select & 8) != 0 && !sending && !rx.Enabled ? 0 : 1u << 31);
            case 0x1C: var f = Flags(); return f | (f & inten & 0x3F) << 8 | (f & inten & 1u << 22) << 8;
            case 0x20: return toic;
            case 0x24: return baud;
            case 0x30: return select;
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
                send.Enqueue((byte)value);
                Next();
                break;
            case 0x04:
                inten = value;
                if((value & 0xF000) != 0) { this.Log(LogLevel.Warning, "Simora: UART flow control and PDMA (UART_INTEN 0x{0:X}) are not modelled", value); }
                break;
            case 0x08:
                control = value & 0xF01F1;
                if((value & 2) != 0) { fifo.Clear(); timeout = false; quiet.Enabled = false; }
                if((value & 4) != 0) { send.Clear(); tx.Enabled = sending = false; }
                break;
            case 0x0C: line = value & 0x3FF; break;
            case 0x18: errors &= ~value; break;
            case 0x20: toic = value & 0xFFFF; break;
            case 0x24: baud = value; break;
            case 0x30:
                select = value & 0xF;
                if((value & 7) != 0) { this.Log(LogLevel.Warning, "Simora: UART_FUNCSEL {0} (IrDA, RS-485, single wire) is not modelled: plain UART", value & 7); }
                Next();
                break;
            default: other[(offset & 0x7F) / 4] = value; break;
            }
            Update();
        }

        protected override void CharWritten()      // a byte from outside is in the base class's queue: put it on the wire
        {
            if(!rx.Enabled) { Run(rx, FrameBits()); }
        }

        protected override void QueueEmptied()
        {
        }

        private uint Flags()
        {
            var level = new[] { 1, 4, 8, 14 }[Math.Min(3, control >> 4 & 0xF)];
            return (fifo.Count >= level ? 1u : 0) | (send.Count == 0 ? 2u : 0) | ((errors & 0x70) != 0 ? 4u : 0) | (timeout ? 0x10u : 0) | ((errors & 0x1000001) != 0 ? 0x20u : 0)
                 | (send.Count == 0 && !sending ? 1u << 22 : 0);
        }

        private void Update() { IRQ.Set((Flags() & inten & 0x40003F) != 0); }

        private double Rate()
        {
            var c1 = sys.Reg(0x214);
            var c3 = sys.Reg(0x21C);
            var sel = new[] { c1 >> 24, c1 >> 28, c3 >> 24, c3 >> 28, c3 >> 16, c3 >> 20, c3 >> 8, c3 >> 12 }[number] & 7;
            var div = number < 2 ? sys.Reg(0x220) >> 8 + 4 * number : sys.Reg(0x230) >> 4 * (number - 2);
            var hz = sel == 0 ? sys.Hxt : sel == 1 ? sys.Pll() : sel == 2 ? sys.Lxt : sel == 3 ? sys.Hirc : sys.Pclk(number % 2);
            var clock = (double)hz / ((div & 0xF) + 1);
            var brd = (baud & 0xFFFF) + 2.0;
            return (baud >> 28 & 3) == 3 ? clock / brd : (baud >> 28 & 3) == 2 ? clock / brd / ((baud >> 24 & 0xF) + 1) : clock / brd / 16;
        }

        private uint FrameBits() { return 1 + 5 + (line & 3) + (line >> 3 & 1) + ((line & 4) != 0 ? 2u : 1u); }

        private void Next()                        // the first byte of the FIFO into the shift register
        {
            if(sending || send.Count == 0 || (select & 8) != 0) { return; }
            shift = send.Dequeue();
            sending = true;
            Run(tx, FrameBits());
        }

        private void Sent()
        {
            tx.Enabled = false;
            if(!sending) { return; }
            sending = false;
            if(sys.HasPin("UART" + number + "_TXD")) { TransmitCharacter(shift); }
            else { sys.Lacks(this, "TXD"); }
            Next();
            Update();
        }

        private void Arrived()
        {
            rx.Enabled = false;
            byte value;
            if(!TryGetCharacter(out value)) { return; }
            if(Count > 0) { Run(rx, FrameBits()); }
            if((select & 8) != 0 || !sys.Clocked(this, 16 + number)) { return; }
            if(!sys.HasPin("UART" + number + "_RXD")) { sys.Lacks(this, "RXD"); return; }
            if(fifo.Count >= 16) { this.Log(LogLevel.Warning, "Simora: receive FIFO overflow, byte 0x{0:X2} lost", value); errors |= 1; }
            else { fifo.Enqueue(value); }
            timeout = false;
            if((inten & 0x800) != 0 && (toic & 0xFF) != 0) { Run(quiet, toic & 0xFF); }
            Update();
        }

        private void Run(LimitTimer timer, uint bits)
        {
            var rate = Rate();
            if(rate < 1) { this.Log(LogLevel.Error, "Simora: the UART's clock source is off: nothing is sent or received"); sending = sending && timer != tx; return; }
            timer.Limit = (ulong)Math.Max(1, Math.Round(bits * 48e6 / rate));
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
            inten = line = errors = toic = select = 0;
            control = 0x101;
            shift = 0;
            baud = 0x0F000000;
            sending = timeout = false;
            fifo.Clear();
            send.Clear();
            Array.Clear(other, 0, other.Length);
            IRQ.Set(false);
        }

        private readonly SimoraNumicroSys sys;
        private readonly int number;
        private readonly LimitTimer tx, rx, quiet;
        private readonly Queue<byte> fifo = new Queue<byte>(), send = new Queue<byte>();
        private readonly uint[] other = new uint[32];
        private uint inten, control, line, errors, toic, baud, select;
        private byte shift;
        private bool sending, timeout;
    }

    // TIMER0 to TIMER3: one-shot, periodic, toggle output and continuous counting from the selected clock.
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
            cmp = extctl = 0;
            timer.Divider = 6;
            flag = output = past = running = fresh = false;
            Follow();
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(!sys.Clocked(this, 2 + number)) { return 0; }
            switch(offset)
            {
            case 0x00: return ctl | (running ? 1u << 25 : 0);
            case 0x04: return cmp;
            case 0x08: return flag ? 1u : 0u;
            case 0x0C: return Count();
            case 0x14: return extctl;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(!sys.Clocked(this, 2 + number)) { return; }
            switch(offset)
            {
            case 0x00:
                if((value & 0x1000400) != 0) { this.Log(LogLevel.Error, "Simora: counting events on a pin (TIMER_CTL EXTCNTEN, INTRGEN) is not modelled"); }
                if((value & 1u << 26) != 0) { Restart(); value &= ~(1u << 30); }
                if(((value ^ ctl) & 0xFF) != 0) { Restart(); }
                ctl = value & ~(1u << 26 | 1u << 25);
                timer.Divider = (value & 0xFF) + 1;
                Aim();
                running = timer.Enabled = (value & 1u << 30) != 0 && timer.Frequency > 1 && (value & 0x1000000) == 0;
                if((value & 1u << 30) != 0 && cmp < 2) { this.Log(LogLevel.Error, "Simora: TIMER_CMP {0} is not allowed (2 or more)", cmp); }
                break;
            case 0x04:
                cmp = value & 0xFFFFFF;
                if(Mode != Continuous) { Restart(); }
                Aim();
                break;
            case 0x08: if((value & 1) != 0) { flag = false; } break;
            case 0x14:
                extctl = value;
                if((value & 8) != 0) { this.Log(LogLevel.Error, "Simora: timer capture (TIMER_EXTCTL CAPEN) is not modelled"); }
                break;
            }
            Update();
        }

        private uint Mode { get { return ctl >> 27 & 3; } }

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
            Update();
        }

        private void Follow()
        {
            var sel = sys.Reg(0x214) >> 8 + 4 * number & 7;
            var hz = sel == 0 ? sys.Hxt : sel == 1 ? sys.Lxt : sel == 2 ? sys.Pclk(number / 2) : sel == 5 ? sys.Lirc : sel == 7 ? sys.Hirc : 0;
            if(hz == 0) { running = timer.Enabled = false; hz = 1; }
            if(timer.Frequency != hz) { timer.Frequency = hz; }
            if((ctl & 1u << 30) != 0 && hz > 1 && (ctl & 0x1000000) == 0) { running = timer.Enabled = true; }
            fresh = false;
        }

        private void Update()
        {
            fresh = false;
            IRQ.Set(flag && (ctl & 1u << 29) != 0);
        }

        private const uint Continuous = 3;
        private const ulong Top = 1UL << 24;

        private readonly IMachine machine;
        private readonly SimoraNumicroSys sys;
        private readonly int number;
        private readonly LimitTimer timer;
        private uint ctl = 5, cmp, extctl;
        private Antmicro.Renode.Peripherals.CPU.TranslationCPU cpu;
        private TimeInterval slice;
        private double perInstruction;
        private ulong seen, ran, last;
        private bool fresh;           // what Count() knows still holds; every write to the timer and every match ends it
        private bool flag, output, past, running;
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
            IRQ.Set((ctl & 0x48) == 0x48);
        }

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
            ctl |= (ctl & 0x50) == 0x50 ? 0x28u : 8u;        // WKF with WKEN and INTEN
            IRQ.Set((ctl & 0x40) != 0);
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
            if(hz == 0) { timer.Enabled = false; return; }
            if(timer.Frequency != hz) { timer.Frequency = hz; }
            if((ctl & 0x80) != 0) { timer.Enabled = true; }
        }

        private readonly SimoraNumicroSys sys;
        private readonly LimitTimer timer;
        private uint ctl = 0x800, alt;
        private bool bitten, waiting;
    }

    // A unit that Simora does not have yet: it keeps what is written and says once that it is not modelled.
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraNumicroMissing : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNumicroMissing(IMachine machine, long size) { this.machine = machine; Size = size; }

        public long Size { get; private set; }
        public void Reset() { regs.Clear(); }
        public uint ReadDoubleWord(long offset) { uint v; Say(); return regs.TryGetValue(offset, out v) ? v : 0; }
        public void WriteDoubleWord(long offset, uint value) { Say(); regs[offset] = value; }

        private void Say()
        {
            if(!said) { said = true; this.Log(LogLevel.Error, "Simora: {0} of this chip is not modelled yet: it only keeps what is written", machine.GetLocalName(this).ToUpper()); }
        }

        private readonly IMachine machine;
        private readonly Dictionary<long, uint> regs = new Dictionary<long, uint>();
        private bool said;
    }
}
