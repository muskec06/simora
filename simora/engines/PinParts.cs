// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: single-wire sensors on Renode GPIO pins, the counterpart of the QEMU GPIO patch (hw/gpio/esp32_gpio.c:
// wave_check, echo_check, ow_edge). Loaded with `include @PinParts.cs`; created and wired in one platform
// description. It sits at an unused bus address only so the monitor can name it (`sysbus.tzpins ArmWave ...`):
//   tzpins: Miscellaneous.SimoraPinParts @ sysbus 0xDFFF0000
//       path: "/tmp/run/pins.log"
//       [0-1] -> gpioPortB@[0-1]
//   gpioPortB:
//       [0-1] -> tzpins@[0-1]
// Input i is the i-th pin the runner listed: the firmware's output level of that pin comes in (OnGPIO), and the
// level the sensor puts on it goes out (Connections[i] -> the port's input i). Sensor levels follow a schedule in
// virtual time (a one-shot LimitTimer, so they land on the instruction, not on the next sync point).
// Events for the runner are appended to `path`: "w <input> <seconds>" (a frame went out), "v <input> <seconds>"
// (a strict 1-Wire slot of 15..60 us).
using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net.Sockets;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraPinParts : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver, INumberedGPIOOutput
    {
        public SimoraPinParts(IMachine machine, string path, int inputs = 8)
        {
            this.machine = machine;
            this.path = path;
            log = new StreamWriter(path, false) { AutoFlush = true };
            var c = new Dictionary<int, IGPIO>();
            for(var i = 0; i < 2 * inputs; i++)   // the second half: the level the firmware gives input i, for the pin watcher
            {
                c[i] = new GPIO();
            }
            Connections = new ReadOnlyDictionary<int, IGPIO>(c);
            pins = Enumerable.Range(0, inputs).Select(_ => new Pin()).ToArray();
            timer = new LimitTimer(machine.ClockSource, Hz, this, "simora-pins", 1, Direction.Ascending,
                                   false, WorkMode.OneShot, true, true);
            timer.LimitReached += Fire;
            clock = new LimitTimer(machine.ClockSource, Hz, this, "simora-pins-clock", ulong.MaxValue >> 8, Direction.Ascending,
                                   true, WorkMode.Periodic, false);
        }

        public IReadOnlyDictionary<int, IGPIO> Connections { get; }
        public long Size => 4;
        public uint ReadDoubleWord(long offset) => 0;
        public void WriteDoubleWord(long offset, uint value) { }
        public void Reset()
        {
            lock(sync)
            {
                foreach(var w in i2cs)
                {
                    w.Talk("RESET", Now());
                    w.Active = w.Sends = false;
                    w.SdaWas = w.SclWas = 1;
                    I2cSda(w, w.Held != 1, Now());             // a line that a part keeps low stays low
                }
                foreach(var w in wires)   // the chip restarted: its selects float up, the parts go on
                {
                    w.Ask("RESET", Now());
                    w.Sel = -1;
                    foreach(var c in w.Selects)
                    {
                        c.Seen = pins[c.Input].WasHigh = false;
                        c.Last = -1;
                    }
                }
            }
        }

        // SPI on pins that the firmware drives by hand, as in Simora's esp32_gpio.c (wires_update): inputs sck, mosi and
        // miso (-1: not wired), then "<input>:<edges>:<name>" for each select. The model process is asked for a byte
        // before its first bit is due and told each whole byte (simora/bridge.py, SpiBusServer).
        public void ArmWires(int port, int sck, int mosi, int miso, string selects)
        {
            lock(sync)
            {
                var w = new Wires { Port = port, Sck = sck, Mosi = mosi, Miso = miso };
                foreach(var t in selects.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    var f = t.Split(':');
                    w.Selects.Add(new Select { Input = int.Parse(f[0], CultureInfo.InvariantCulture), Edges = f[1], Name = f[2] });
                }
                wires.Add(w);
                foreach(var i in w.Selects.Select(c => c.Input).Concat(new[] { sck }))
                {
                    pins[i].OnWires = true;
                }
            }
        }

        // I2C on two pins that the firmware drives by hand, as in Simora's esp32_gpio.c (i2cw_update). The model process hears each whole byte
        // and is asked for each byte that a part sends (simora/bridge.py, I2cWires). A part changes SDA at the falling edge of SCL.
        public void ArmI2c(int port, int sda, int scl)
        {
            lock(sync)
            {
                i2cs.Add(new HandI2c { Port = port, Sda = sda, Scl = scl });
                pins[sda].OnI2c = pins[scl].OnI2c = true;
            }
        }

        // A part keeps a line low: 1 SDA, until the firmware has clocked SCL `pulses` times, 2 SCL, 0 it lets go (i2cw_hold there).
        public void HoldI2c(int sda, int line, int pulses)
        {
            lock(sync)
            {
                var w = i2cs.First(x => x.Sda == sda);
                if(line == 1 && w.Held != 1)                   // the byte that was under way is lost
                {
                    w.Active = w.Sends = false;
                }
                if(w.Held == 1 && line != 1)
                {
                    w.SdaWas = 1;
                }
                w.Held = line;
                w.Pulses = pulses;
                Set(w.Sda, line != 1);
                Set(w.Scl, line != 2);
                I2cEdge(w, Now());
            }
        }

        private void I2cEdge(HandI2c w, long now)
        {
            int sda = pins[w.Sda].Out == 0 ? 0 : 1, scl = pins[w.Scl].Out == 0 || w.Held == 2 ? 0 : 1, sdaWas = w.SdaWas, sclWas = w.SclWas;
            if(w.Held == 1)                                    // whatever the firmware says: the part only counts the clocks
            {
                w.SclWas = scl;
                w.SdaWas = 0;
                if(scl == 1 && sclWas == 0 && --w.Pulses <= 0)
                {
                    w.Held = 0;
                    w.SdaWas = sda;
                    I2cSda(w, true, now);
                }
                return;
            }
            w.SdaWas = sda;
            w.SclWas = scl;
            if(scl == 1 && sclWas == 1 && sda != sdaWas)       // START, STOP
            {
                w.Active = w.First = sda == 0;
                w.Bits = w.In = 0;
                w.Sends = false;
                if(sda == 1)
                {
                    w.Talk("P", now);
                }
                I2cSda(w, true, now);
            }
            else if(!w.Active || scl == sclWas)
            {
            }
            else if(scl == 1)
            {
                w.Bits++;
                if(w.Bits <= 8 ? !w.Sends : w.Sends)           // a bit of the firmware, or its acknowledge
                {
                    w.In = w.In << 1 | sda;
                }
            }
            else if(w.Bits == 8)
            {
                if(w.Sends)
                {
                    w.In = 0;
                    I2cSda(w, true, now);                      // the firmware acknowledges
                }
                else
                {
                    w.Acked = w.Talk(string.Format(CultureInfo.InvariantCulture, "W {0:X2} {1}", w.In & 0xFF, w.First ? 1 : 0), now) == "1";
                    I2cSda(w, !w.Acked, now);
                }
            }
            else
            {
                if(w.Bits == 9)
                {
                    var more = w.Sends ? w.In == 0 : w.Acked && w.First && (w.In & 1) != 0;
                    w.Active = w.Sends ? more : w.Acked;       // nobody there, or the last byte: wait for START or STOP
                    w.Sends = more;
                    w.First = false;
                    w.Bits = w.In = 0;
                    if(more)
                    {
                        w.Answer = int.Parse(w.Talk("R", now), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                    }
                }
                I2cSda(w, !w.Sends || ((w.Answer >> (7 - w.Bits)) & 1) != 0, now);
            }
        }

        private void I2cSda(HandI2c w, bool level, long now)
        {
            if(pins[w.Sda].Line != (level ? 1 : 0))
            {
                HxSched(w.Sda, level, now, false, -1);
            }
        }

        private void WireEdge(Wires w, long now)
        {
            var sel = -1;
            for(var i = 0; i < w.Selects.Count; i++)
            {
                var c = w.Selects[i];
                var p = pins[c.Input];
                var level = p.Output == 1 ? p.Odr : 1;
                var dc = c.Edges[0] == '-';
                c.Seen |= dc || p.WasHigh;   // a select counts once the firmware has driven it high
                if(c.Seen && level != c.Last)
                {
                    c.Last = level;
                    w.Ask("C " + c.Name + " " + level, now);
                }
                if(c.Seen && !dc && c.Last == 0 && sel < 0)
                {
                    sel = i;
                }
            }
            var clk = pins[w.Sck].Out == 1 ? 1 : 0;
            if(sel != w.Sel)
            {
                w.Sel = sel;
                w.Bits = w.In = 0;
                w.Clk = clk;
                var level = true;                                // nobody drives MISO: high
                if(sel >= 0)
                {
                    w.Edge = w.Selects[sel].Edges[clk];
                    w.Ask("P 0 0", now);
                    level = w.Edge == 'f' || (w.Answer & 0x80) != 0;
                }
                Miso(w, level, now);
                return;
            }
            if(sel < 0 || clk == w.Clk)
            {
                return;
            }
            w.Clk = clk;
            var sample = (w.Edge == 'r') == (clk == 1);
            if(sample)
            {
                w.In = w.In << 1 | (w.Mosi >= 0 && pins[w.Mosi].Out == 1 ? 1 : 0);
                w.Bits++;
                if(w.Bits == 8)
                {
                    var got = w.In & 0xFF;
                    w.Bits = w.In = 0;
                    w.Ask(string.Format(CultureInfo.InvariantCulture, "W {0:X2} {1:X2}", got, w.Answer), now);
                }
                else if(w.Late)
                {
                    w.Ask("P " + w.Bits + " " + w.In, now);
                }
            }
            if(!sample || w.Edge == 'F')
            {
                Miso(w, ((w.Answer >> (7 - w.Bits)) & 1) != 0, now);
            }
        }

        private void Miso(Wires w, bool level, long now)
        {
            if(w.Miso >= 0 && pins[w.Miso].Line != (level ? 1 : 0))
            {
                HxSched(w.Miso, level, now, false, -1);
            }
        }

        // DHT-style frame: when the firmware stops holding input i low after at least minLow ns, after `wait` the
        // sensor pulls low for respLow, releases for respHigh, then per bit (MSB first) low bitLow and high high0
        // or high1, ends with endLow and releases. ArmWave(i, 0, ...) disarms.
        public void ArmWave(int i, long minLow, long wait, long respLow, long respHigh, long bitLow, long high0,
                            long high1, long endLow, int nbits, string hex)
        {
            lock(sync)
            {
                var w = pins[i];
                w.WaveArmed = minLow > 0 && nbits > 0;
                w.MinLow = minLow;
                w.Wave = new[] { wait, respLow, respHigh, bitLow, high0, high1, endLow };
                w.NBits = nbits;
                w.Bits = HexBytes(hex.PadLeft((nbits + 7) / 8 * 2, '0'));
            }
        }

        // HC-SR04: when the firmware ends a high pulse of at least minHigh ns on input trig, input echo goes high
        // `delay` later for `width`. width 0 disarms.
        public void ArmEcho(int trig, int echo, long minHigh, long delay, long width)
        {
            lock(sync)
            {
                var e = pins[trig];
                e.EchoArmed = width > 0;
                e.EchoPin = echo;
                e.MinHigh = minHigh;
                e.EchoDelay = delay;
                e.EchoWidth = width;
            }
        }

        // HX711 (Avia Semiconductor datasheet), as hx_edge in the QEMU patch: input sck is PD_SCK, dout DOUT; period
        // and settle in ns, codes (24-bit) for channel A gain 128, channel B gain 32, channel A gain 64. The first
        // arm powers the chip up; later ones change the codes only. period 0 disarms.
        public void ArmHx711(int sck, int dout, long period, long settle, int codeA128, int codeB32, int codeA64)
        {
            lock(sync)
            {
                var h = pins[sck];
                if(period <= 0)
                {
                    h.HxArmed = false;
                    return;
                }
                var fresh = !h.HxArmed || h.HxDout != dout;
                h.HxDout = dout;
                h.HxPeriod = period;
                h.HxSettle = settle;
                h.HxCode = new[] { codeA128 & 0xFFFFFF, codeB32 & 0xFFFFFF, codeA64 & 0xFFFFFF };
                h.HxArmed = true;
                if(fresh)   // power-up: DOUT high until the first conversion has settled
                {
                    var now = Now();
                    h.HxPulses = 0;
                    h.HxGain = 0;
                    h.HighSince = now;
                    h.HxT0 = h.HxReady = now + settle;
                    HxSched(dout, true, now, false, h.HxReady);
                }
            }
        }

        // Key matrix (keypad), as kp_update in the QEMU patch: rows and cols are comma-separated input numbers,
        // pressed has bit r * ncols + c. A pin the firmware drives low pulls the other end of each pressed key on it
        // low; the other matrix pins are held high (the firmware's pull-ups). slot 0 or 1; empty rows disarm.
        public void ArmKeypad(int slot, string rows, string cols, ulong pressed)
        {
            lock(sync)
            {
                if(string.IsNullOrEmpty(rows))
                {
                    keypads[slot] = null;
                    return;
                }
                var k = keypads[slot] ?? new Keypad();
                k.Rows = rows.Split(',').Select(int.Parse).ToArray();
                k.Cols = cols.Split(',').Select(int.Parse).ToArray();
                k.Pressed = pressed;
                foreach(var i in k.Rows.Concat(k.Cols))
                {
                    pins[i].KpSlot = slot;
                }
                keypads[slot] = k;
                KpUpdate(k, Now(), true);
            }
        }

        // Analog multiplexer (CD74HC4067 / 74HC4051), as amux_update in the QEMU patch: sel are comma-separated input
        // numbers S0.., the channel the firmware selects puts its voltage (volts, comma-separated) on ADC channel
        // `channel` of peripheral `adc` (its SetChannelVoltage). A select pin that is not an output counts as 0.
        // slot 0 or 1; an empty sel disarms.
        public void ArmAmux(int slot, string sel, string adc, int channel, string volts)
        {
            lock(sync)
            {
                if(string.IsNullOrEmpty(sel))
                {
                    amuxes[slot] = null;
                    return;
                }
                IPeripheral per;
                if(!machine.TryGetByName("sysbus." + adc, out per))
                {
                    throw new ArgumentException("no peripheral " + adc);
                }
                var a = new Amux
                {
                    Sel = sel.Split(',').Select(int.Parse).ToArray(),
                    Volts = volts.Split(',').Select(v => double.Parse(v, CultureInfo.InvariantCulture)).ToArray(),
                    Adc = per,
                    Set = per.GetType().GetMethod("SetChannelVoltage", new[] { typeof(int), typeof(double) }),
                    Channel = channel
                };
                if(a.Set == null)
                {
                    throw new ArgumentException(adc + " has no SetChannelVoltage(int, double)");
                }
                foreach(var i in a.Sel)
                {
                    pins[i].AmSlot = slot;
                }
                amuxes[slot] = a;
                AmuxUpdate(a, true);
            }
        }

        private void AmuxUpdate(Amux a, bool force)
        {
            var ch = 0;
            for(var j = 0; j < a.Sel.Length; j++)
            {
                var p = pins[a.Sel[j]];
                ch |= (p.Output == 1 && p.Odr == 1 ? 1 : 0) << j;
            }
            if(force || ch != a.Last)
            {
                a.Last = ch;
                a.Set.Invoke(a.Adc, new object[] { a.Channel, a.Volts[ch] });
            }
        }

        // 74HC165 (TI SN74HC165 function table), as sr165 in the QEMU patch: input shld is SH/LD, clk CLK, qh QH;
        // data bit 7 = H .. bit 0 = A. SH/LD low loads (QH = H); SH/LD high, CLK rising shifts towards H (SER = 0).
        // The first arm clears the register; later ones change the parallel inputs only.
        public void ArmShift165(int shld, int clk, int qh, int data)
        {
            lock(sync)
            {
                var r = pins[shld];
                var fresh = !r.SrArmed;
                r.SrArmed = true;
                r.SrClk = clk;
                r.SrQh = qh;
                r.SrData = data & 0xFF;
                pins[clk].SrShld = shld;
                if(fresh)
                {
                    r.SrReg = 0;
                    r.SrShldWas = r.Out;
                    r.SrClkWas = pins[clk].Out;
                }
                Sr165(r, Now(), fresh);
            }
        }

        // TM1637 (Titan Micro datasheet), as tm_ack in the QEMU patch: from the firmware's levels of inputs clk and
        // dio, DIO falling with CLK high starts a frame and rising stops it; the chip pulls dio low at the falling
        // edge of every 8th clock and lets it go at the 9th (ACK). The CLK fall after the start is not a clock.
        public void ArmTm1637(int clk, int dio)
        {
            lock(sync)
            {
                var t = pins[clk];
                t.TmArmed = dio >= 0;
                t.TmDio = dio;
                t.TmFrame = false;
                t.TmClocks = 0;
                t.TmClkWas = t.Out;
                t.TmDioWas = dio < 0 ? -1 : pins[dio].Out;
                if(dio >= 0)
                {
                    pins[dio].TmClk = clk;
                }
            }
        }

        // DS18B20 (Maxim datasheet), as ow_edge in the QEMU patch: reset and presence, read/skip/match ROM,
        // convert T (93.75..750 ms when strict), read and write scratchpad; temp in 1/16 C.
        public void ArmOneWire(int i, string rom, int temp, int th, int tl, int cfg, bool strict, string name)
        {
            lock(sync)
            {
                var o = pins[i];
                if(!o.OwArmed)
                {
                    o.Scratch = new byte[] { 0x50, 0x05, (byte)th, (byte)tl, (byte)((cfg & 0x60) | 0x1F), 0xFF, 0x0C, 0x10, 0 };
                    o.State = OwIdle;
                    o.ConvEnd = o.ConvFrom = 0;
                }
                o.Rom = HexBytes(rom);
                o.TempNext = (short)temp;
                o.Strict = strict;
                o.OwArmed = true;
                o.Name = name;
            }
        }

        // Puts a level on input i now (idle levels, pull-ups).
        public void Drive(int i, bool level)
        {
            lock(sync)
            {
                Set(i, level);
            }
        }

        // Levels at virtual-time offsets from now (comma-separated ns, and a 0/1 string), replacing what was
        // still pending for input i: a switch's contact bounce (Simora's press with bounce_ms).
        public void Burst(int i, string offsetsNs, string levels)
        {
            lock(sync)
            {
                var now = Now();
                var o = offsetsNs.Split(',').Select(long.Parse).ToArray();
                schedule.RemoveAll(s => s.Item2 == i);
                for(var k = 0; k < o.Length && k < levels.Length; k++)
                {
                    schedule.Add(Tuple.Create(now + o[k], i, levels[k] == '1'));
                }
                Rearm(now);
            }
        }

        // A square wave on input i with `half` ns between edges (a fan's tachometer), from now on until the next call; a new `half`
        // counts from the next edge. 0 stops it, and the line rests high.
        public void Square(int i, long half)
        {
            lock(sync)
            {
                var running = pins[i].Half > 0;
                pins[i].Half = half;
                if(half <= 0)
                {
                    schedule.RemoveAll(s => s.Item2 == i);
                    Set(i, true);
                }
                else if(!running)
                {
                    schedule.Add(Tuple.Create(Now() + half, i, false));
                }
                Rearm(Now());
            }
        }

        // The firmware's output level (ODR) of input i, as the port passes it on.
        public void OnGPIO(int number, bool value)
        {
            if(number < 0 || number >= pins.Length)
            {
                return;
            }
            lock(sync)
            {
                if(driving)
                {
                    return;   // the port passing on our own level
                }
                pins[number].Odr = value ? 1 : 0;
                Update(number);
            }
        }

        // Renode's STM32 GPIO port knows neither a release by switching to input (single-wire drivers) nor open
        // drain: watch the port's mode registers for input i's pin, and give IDR the line level: push-pull
        // output = ODR, open drain = ODR and the sensor, input = the sensor (pull-up idle).
        // MODER (offset 0), OTYPER (4), IDR (0x10), ODR (0x14); on the F1 (RM0008 9.2) CRL and CRH (0, 4) hold four
        // bits per pin, MODE (0 = input) and CNF (output: bit 0 open drain, bit 1 alternate function), IDR is 8, ODR 0xC.
        public void WatchMode(int i, string port, int pin)
        {
            IPeripheral per;
            if(!machine.TryGetByName("sysbus." + port, out per))
            {
                throw new ArgumentException("no peripheral " + port);
            }
            var bus = (IBusPeripheral)per;
            if(per.GetType().Name == "NRF52840_GPIO")
            {
                WatchNrf(i, bus, port == "gpio1" ? 0x50000300UL : 0x50000000UL, pin);
                return;
            }
            if(per.GetType().Name == "SimoraImxrtGpio")
            {
                WatchImxrt(i, bus, pin);
                return;
            }
            if(per.GetType().Name == "SimoraNumicroGpio")
            {
                WatchNumicro(i, bus, pin);
                return;
            }
            if(per.GetType().Name == "SimoraSamPort")    // SAM D21: the port tells by itself whether it drives the pin (Samd21.cs, Watch)
            {
                pins[i].PortPin = pin;
                pins[i].Output = 0;
                Action<bool, bool> told = (drives, level) =>
                {
                    lock(sync)
                    {
                        pins[i].Output = drives ? 1 : 0;
                        if(drives) { pins[i].Odr = level ? 1 : 0; }
                        Update(i);
                    }
                };
                per.GetType().GetMethod("Watch").Invoke(per, new object[] { pin, told });
                return;
            }
            var f1 = per.GetType().Name == "STM32F1GPIOPort";
            var b = machine.SystemBus.GetRegistrationPoints(bus).First().Range.StartAddress;
            pins[i].PortPin = pin;
            Port port_;
            if(!ports.TryGetValue(bus, out port_))
            {
                ports[bus] = port_ = new Port();
                if(!f1)
                {
                    // Renode's port does not keep OTYPER (reads give 0, so a read-modify-write for another pin would
                    // clear ours): keep it here and answer its reads too.
                    machine.SystemBus.AddWatchpointHook(b + 4, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) =>
                    {
                        lock(sync)
                        {
                            port_.Otyper = (uint)value;
                        }
                    });
                }
                else
                {
                    // Renode's F1 port drops a BSRR or BRR write for a pin that is an input; the chip's ODR takes it, and the pin leaves
                    // that level once it becomes an output ("write 0, then output", as many software I2C drivers do)
                    foreach(var reg in new[] { 0x10UL, 0x14UL })
                    {
                        machine.SystemBus.AddWatchpointHook(b + reg, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) =>
                        {
                            var set = reg == 0x10UL ? (uint)value & 0xFFFF : 0;
                            var clear = (reg == 0x10UL ? (uint)(value >> 16) : (uint)value) & 0xFFFF & ~set;
                            var odr = machine.SystemBus.ReadDoubleWord(b + 0xC);
                            if(((odr | set) & ~clear) != odr)
                            {
                                machine.SystemBus.WriteDoubleWord(b + 0xC, (odr | set) & ~clear);
                            }
                        });
                    }
                }
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(bus, (value, offset) =>
                    offset == (f1 ? 0x8 : 0x10) ? Idr(port_, value) : offset == 4 && !f1 ? port_.Otyper : value);
            }
            port_.Inputs.Add(i);
            var modeAt = b + (ulong)(f1 && pin > 7 ? 4 : 0);
            machine.SystemBus.AddWatchpointHook(modeAt, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) =>
            {
                lock(sync)
                {
                    if(f1)
                    {
                        var cfg = (value >> (4 * (pin & 7))) & 0xF;
                        pins[i].Output = (cfg & 3) != 0 && (cfg & 8) == 0 ? 1 : 0;
                        port_.Otyper = (cfg & 4) != 0 ? port_.Otyper | (1u << pin) : port_.Otyper & ~(1u << pin);
                    }
                    else
                    {
                        pins[i].Output = ((value >> (2 * pin)) & 3) == 1 ? 1 : 0;
                    }
                    if(pins[i].Output == 1)   // ODR written while the pin was an input reached no connection:
                    {                          // take it from the port (an open-drain pin is set high before)
                        pins[i].Odr = (int)((machine.SystemBus.ReadDoubleWord(b + (ulong)(f1 ? 0xC : 0x14)) >> pin) & 1);
                    }
                    Update(i);
                }
            });
        }

        // nRF52840 (Product Specification v1.1, 6.9): DIR (0x514), DIRSET, DIRCLR and PIN_CNF[n] (0x700 + 4 n: bit 0 DIR,
        // bits 8..10 DRIVE, 6 and 7 leave the high side open). IN is 0x510.
        private void WatchNrf(int i, IBusPeripheral bus, ulong b, int pin)
        {
            var gpio = (Antmicro.Renode.Peripherals.GPIOPort.NRF52840_GPIO)bus;
            var at = b + 0x510 - machine.SystemBus.GetRegistrationPoints(bus).First().Range.StartAddress;
            pins[i].PortPin = pin;
            pins[i].Output = 0;
            Port port_;
            if(!ports.TryGetValue(bus, out port_))
            {
                ports[bus] = port_ = new Port();
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(bus, (value, offset) => (ulong)offset == at ? Idr(port_, value) : value);
            }
            port_.Inputs.Add(i);
            // The port keeps an OUT bit written while the pin is an input to itself, and applies it when DIR turns.
            var kept = gpio.Pins[pin].GetType().GetField("bufferedOutputValue", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance);
            Action<int> turn = output =>
            {
                if(output == 1 && pins[i].Output != 1)
                {
                    pins[i].Odr = (bool)kept.GetValue(gpio.Pins[pin]) ? 1 : 0;
                }
                pins[i].Output = output;
                Update(i);
            };
            Action<ulong, Action<uint>> on = (offset, act) =>
                machine.SystemBus.AddWatchpointHook(b + offset, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) =>
                {
                    lock(sync)
                    {
                        act((uint)value);
                    }
                });
            on(0x514, value => turn((int)(value >> pin & 1)));
            on(0x518, value => { if((value >> pin & 1) != 0) { turn(1); } });
            on(0x51C, value => { if((value >> pin & 1) != 0) { turn(0); } });
            on(0x700 + 4 * (ulong)pin, value =>
            {
                port_.Otyper = (value >> 8 & 7) >= 6 ? port_.Otyper | (1u << pin) : port_.Otyper & ~(1u << pin);
                turn((int)(value & 1));
            });
        }

        // M031/M032 (TRM 6.5): MODE (0x00) has two bits a pin, 0 input, 1 push-pull, 2 open drain, 3 quasi-bidirectional: all but the input put
        // DOUT (0x08) on the line. The port tells DOUT itself and gives the firmware the level of the line (Numicro.cs, Line).
        private void WatchNumicro(int i, IBusPeripheral bus, int pin)
        {
            var b = machine.SystemBus.GetRegistrationPoints(bus).First().Range.StartAddress;
            pins[i].PortPin = pin;
            pins[i].Output = 0;
            machine.SystemBus.AddWatchpointHook(b, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) =>
            {
                lock(sync)
                {
                    pins[i].Output = (value >> 2 * pin & 3) != 0 ? 1 : 0;
                    if(pins[i].Output == 1) { pins[i].Odr = (int)(machine.SystemBus.ReadDoubleWord(b + 0x08) >> pin & 1); }
                    Update(i);
                }
            });
        }

        // i.MX RT (RT1064 reference manual, GPIO): DR (0x00), GDIR (0x04), PSR (0x08), DR_SET (0x84), DR_CLEAR (0x88), DR_TOGGLE (0x8C).
        // The port hands a pin on as low while it is an input, so the direction decides here whether the pin drives the line.
        private void WatchImxrt(int i, IBusPeripheral bus, int pin)
        {
            var b = machine.SystemBus.GetRegistrationPoints(bus).First().Range.StartAddress;
            pins[i].PortPin = pin;
            pins[i].Output = 0;
            Port port_;
            if(!ports.TryGetValue(bus, out port_))
            {
                ports[bus] = port_ = new Port();
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(bus, (value, offset) => offset == 0x08 ? Idr(port_, value) : value);
            }
            port_.Inputs.Add(i);
            var data = 0;
            Action<ulong, Func<int, int>> on = (offset, next) =>
                machine.SystemBus.AddWatchpointHook(b + offset, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) =>
                {
                    lock(sync)
                    {
                        var bit = (int)(value >> pin & 1);
                        if(offset == 0x04)
                        {
                            pins[i].Output = bit;
                        }
                        else
                        {
                            data = next(bit);
                        }
                        pins[i].Odr = data;
                        Update(i);
                    }
                });
            on(0x00, bit => bit);
            on(0x04, null);
            on(0x84, bit => data | bit);
            on(0x88, bit => data & ~bit);
            on(0x8C, bit => data ^ bit);
        }

        private uint Idr(Port port, uint value)
        {
            lock(sync)
            {
                foreach(var i in port.Inputs)
                {
                    var p = pins[i];
                    var openDrain = ((port.Otyper >> p.PortPin) & 1) != 0;
                    var line = p.Output == 1 ? (openDrain ? p.Odr & p.Line : p.Odr) : p.Line;
                    value = line == 1 ? value | (1u << p.PortPin) : value & ~(1u << p.PortPin);
                }
            }
            return value;
        }

        // Called with the lock held: the line level the firmware leaves (an input pin is released: high).
        private void Update(int number)
        {
            var p = pins[number];
            var level = p.Output == 0 ? 1 : p.Odr;
            p.WasHigh |= p.Output == 1 && p.Odr == 1;
            if(level < 0 || level == p.Out)
            {
                return;
            }
            var was = p.Out;
            p.Out = level;
            Connections[pins.Length + number].Set(level == 1);
            if(p.KpSlot >= 0 && keypads[p.KpSlot] != null)   // a key matrix pin
            {
                KpUpdate(keypads[p.KpSlot], Now(), false);
            }
            if(p.AmSlot >= 0 && amuxes[p.AmSlot] != null)   // an analog multiplexer's select input
            {
                AmuxUpdate(amuxes[p.AmSlot], false);
            }
            var sr = p.SrArmed ? number : p.SrShld;   // a 74HC165's SH/LD or CLK
            if(sr >= 0 && pins[sr].SrArmed)
            {
                Sr165(pins[sr], Now(), false);
            }
            if(p.OnWires)   // SPI by hand: a select or its clock
            {
                foreach(var w in wires)
                {
                    WireEdge(w, Now());
                }
            }
            if(p.OnI2c)    // I2C by hand
            {
                foreach(var w in i2cs)
                {
                    if(w.Sda == number || w.Scl == number)
                    {
                        I2cEdge(w, Now());
                    }
                }
            }
            var tm = p.TmArmed ? number : p.TmClk;   // a TM1637's clk or dio: every level, the first one too
            if(tm >= 0 && pins[tm].TmArmed)
            {
                TmAck(pins[tm], Now());
            }
            if(was < 0)
            {
                return;
            }
            if((p.WaveArmed || p.EchoArmed || p.OwArmed) && machine.SystemBus.TryGetCurrentCPU(out var current) && current is TranslationCPU cpu)
            {
                cpu.SyncTime();   // else up to 5 us late or early: a 10 us pulse of Arduino's delayMicroseconds() read as 8 to 15
            }
            var now = Now();
            var high = level == 1;
            WaveEdge(number, p, high, now);
            EchoEdge(p, high, now);
            OwEdge(number, p, high, now);
            HxEdge(p, high, now);
        }

        private void KpUpdate(Keypad k, long now, bool force)
        {
            var pulled = new HashSet<int>();
            for(var r = 0; r < k.Rows.Length; r++)
            {
                for(var c = 0; c < k.Cols.Length; c++)
                {
                    if(((k.Pressed >> (r * k.Cols.Length + c)) & 1) == 0)
                    {
                        continue;
                    }
                    if(pins[k.Rows[r]].Out == 0)
                    {
                        pulled.Add(k.Cols[c]);
                    }
                    if(pins[k.Cols[c]].Out == 0)
                    {
                        pulled.Add(k.Rows[r]);
                    }
                }
            }
            foreach(var i in k.Rows.Concat(k.Cols))
            {
                var high = !pulled.Contains(i);
                bool was;
                if(force || !k.Want.TryGetValue(i, out was) || was != high)
                {
                    k.Want[i] = high;
                    HxSched(i, high, now + 100, false, -1);
                }
            }
        }

        private void Sr165(Pin r, long now, bool reload)
        {
            var shld = r.Out;
            var clk = pins[r.SrClk].Out;
            var before = r.SrReg;
            if(shld == 0)
            {
                r.SrReg = r.SrData;
            }
            else if(shld == 1 && clk == 1 && r.SrClkWas == 0 && r.SrShldWas == 1)
            {
                r.SrReg = (r.SrReg << 1) & 0xFF;
            }
            if(r.SrReg != before || reload)
            {
                HxSched(r.SrQh, ((r.SrReg >> 7) & 1) != 0, now + 100, false, -1);
            }
            r.SrShldWas = shld;
            r.SrClkWas = clk;
        }

        private void TmAck(Pin t, long now)
        {
            var clk = t.Out;   // t is the clk input
            var dio = pins[t.TmDio].Out;
            if(clk < 0 || dio < 0 || t.TmClkWas < 0 || t.TmDioWas < 0)   // a line's level not known yet
            {
            }
            else if(dio != t.TmDioWas && clk == 1 && t.TmClkWas == 1)   // start or stop
            {
                t.TmFrame = dio == 0;
                t.TmClocks = -1;
                if(!t.TmFrame)
                {
                    HxSched(t.TmDio, true, now + 100, false, -1);
                }
            }
            else if(t.TmFrame && t.TmClkWas == 1 && clk == 0)
            {
                t.TmClocks = (t.TmClocks + 1) % 9;
                if(t.TmClocks == 8 || t.TmClocks == 0)
                {
                    HxSched(t.TmDio, t.TmClocks != 8, now + 100, false, -1);
                }
            }
            t.TmClkWas = clk;
            t.TmDioWas = dio;
        }

        // Called with the lock held: replaces the pending levels of pin with level at `at` and level2 at at2 (>= 0).
        private void HxSched(int pin, bool level, long at, bool level2, long at2)
        {
            schedule.RemoveAll(s => s.Item2 == pin);
            schedule.Add(Tuple.Create(at, pin, level));
            if(at2 >= 0)
            {
                schedule.Add(Tuple.Create(at2, pin, level2));
            }
            Rearm(Now());
        }

        // HX711: each PD_SCK rising edge shifts the next bit out on DOUT 0.1 us later (datasheet T2), MSB first; the
        // 25th sets DOUT high, and 25/26/27 pulses pick the next conversion's channel and gain. PD_SCK high for 60 us
        // powers down; the next low resets (channel A, gain 128). A gain change waits `settle` for its first result.
        private void HxEdge(Pin h, bool high, long now)
        {
            if(!h.HxArmed)
            {
                return;
            }
            const long t2 = 100;
            if(!high)
            {
                if(now - h.HighSince >= 60000)
                {
                    h.HxPulses = 0;
                    h.HxGain = 0;
                    h.HxT0 = h.HxReady = now + h.HxSettle;
                    HxSched(h.HxDout, true, now, false, h.HxReady);
                }
                return;
            }
            h.HighSince = now;
            if(h.HxPulses >= 25 && now >= h.HxReady)   // a new conversion is out: the last read chose its gain
            {
                h.HxGain = Math.Min(h.HxPulses, 27) - 25;
                h.HxPulses = 0;
            }
            if((h.HxPulses == 0 && now < h.HxReady) || h.HxPulses >= 27)
            {
                return;
            }
            h.HxPulses++;
            if(h.HxPulses <= 24)
            {
                HxSched(h.HxDout, ((h.HxCode[h.HxGain] >> (24 - h.HxPulses)) & 1) != 0, now + t2, false, -1);
                return;
            }
            if(h.HxPulses - 25 != h.HxGain)
            {
                h.HxT0 = h.HxReady = now + h.HxSettle;
            }
            else
            {
                h.HxReady = now < h.HxT0 ? h.HxT0 : h.HxT0 + ((now - h.HxT0) / h.HxPeriod + 1) * h.HxPeriod;
            }
            HxSched(h.HxDout, true, now + t2, false, h.HxReady);
        }

        private void WaveEdge(int i, Pin w, bool high, long now)
        {
            if(!w.WaveArmed)
            {
                return;
            }
            if(!high)
            {
                w.LowSince = now;
                return;
            }
            if(now - w.LowSince < w.MinLow)
            {
                return;
            }
            var t = now + w.Wave[0];
            Action<bool, long> at = (lv, dt) => { schedule.Add(Tuple.Create(t, i, lv)); t += dt; };
            at(false, w.Wave[1]);
            at(true, w.Wave[2]);
            for(var b = 0; b < w.NBits; b++)
            {
                at(false, w.Wave[3]);
                at(true, ((w.Bits[b / 8] >> (7 - b % 8)) & 1) != 0 ? w.Wave[5] : w.Wave[4]);
            }
            at(false, w.Wave[6]);
            at(true, 0);
            Event("w", i, now);
            Rearm(now);
        }

        private void EchoEdge(Pin e, bool high, long now)
        {
            if(!e.EchoArmed)
            {
                return;
            }
            if(high)
            {
                e.HighSince = now;
                return;
            }
            if(now - e.HighSince < e.MinHigh)
            {
                return;
            }
            schedule.Add(Tuple.Create(now + e.EchoDelay, e.EchoPin, true));
            schedule.Add(Tuple.Create(now + e.EchoDelay + e.EchoWidth, e.EchoPin, false));
            Rearm(now);
        }

        private void OwEdge(int i, Pin o, bool high, long now)
        {
            if(!o.OwArmed)
            {
                return;
            }
            if(!high)   // a slot or a reset starts
            {
                o.Fall = now;
                var bit = 1;
                if(o.State == OwTx)
                {
                    bit = (o.Tx[o.TxBit / 8] >> (o.TxBit % 8)) & 1;   // LSB first
                    if(++o.TxBit == o.TxLen)
                    {
                        o.State = o.NBytes == -1 ? OwFunc : OwIdle;
                        o.NBytes = 0;
                    }
                }
                else if(o.State == OwSearch)
                {
                    if(o.TxBit % 3 < 2)
                    {
                        bit = ((o.Rom[o.TxBit / 24] >> (o.TxBit / 3 % 8)) & 1) ^ (o.TxBit % 3);
                    }
                    o.TxBit++;
                }
                else if(o.State == OwBusy)
                {
                    Settle(o, now);
                    bit = o.ConvEnd != 0 ? 0 : 1;
                }
                if(bit == 0)
                {
                    schedule.Add(Tuple.Create(now, i, false));
                    schedule.Add(Tuple.Create(now + 30000, i, true));
                    Rearm(now);
                }
                return;
            }
            if(o.Line == 1) { Set(i, true); }
            var low = now - o.Fall;   // released
            if(low >= 480000)         // reset: presence 30 us later for 120 us
            {
                Settle(o, now);
                o.State = OwRom;
                o.BitCount = 0;
                o.Cur = 0;
                o.NBytes = 0;
                schedule.Add(Tuple.Create(now + 30000, i, false));
                schedule.Add(Tuple.Create(now + 150000, i, true));
                Rearm(now);
                return;
            }
            var chosen = o.State == OwSearch && o.TxBit % 3 == 0;   // the host's choice: another ROM's bit ends the search for this one
            if(chosen || o.State == OwRom || o.State == OwMatch || o.State == OwFunc || o.State == OwWrite)
            {
                if(o.Strict && low >= 15000 && low < 60000)
                {
                    Event("v", i, now);   // neither a 1 (< 15 us) nor a 0 (>= 60 us)
                }
                if(chosen)
                {
                    var k = o.TxBit / 3 - 1;
                    if((low < 15000 ? 1 : 0) != ((o.Rom[k / 8] >> (k % 8)) & 1) || k == 63)
                    {
                        o.State = OwIdle;
                    }
                    return;
                }
                o.Cur |= (low < 15000 ? 1 : 0) << o.BitCount;
                if(++o.BitCount == 8)
                {
                    var b = (byte)o.Cur;
                    o.BitCount = 0;
                    o.Cur = 0;
                    OwByte(o, b, now);
                }
            }
        }

        private void OwByte(Pin o, byte b, long now)
        {
            switch(o.State)
            {
            case OwRom:
                if(b == 0x33)
                {
                    Send(o, o.Rom, 8);
                    o.NBytes = -1;   // then function commands
                }
                else if(b == 0xCC)
                {
                    o.State = OwFunc;
                }
                else if(b == 0x55)
                {
                    o.State = OwMatch;
                    o.RxLen = 0;
                }
                else if(b == 0xF0)   // for each ROM bit three slots: the bit, its complement, the host's choice
                {
                    o.State = OwSearch;
                    o.TxBit = 0;
                }
                else
                {
                    o.State = OwIdle;   // alarm search and the rest: wait for a reset
                }
                break;
            case OwMatch:
                o.Rx[o.RxLen++] = b;
                if(o.RxLen == 8)
                {
                    o.State = o.Rx.SequenceEqual(o.Rom) ? OwFunc : OwIdle;
                }
                break;
            case OwFunc:
                if(b == 0x44)
                {
                    o.ConvFrom = now;
                    o.ConvEnd = now + (o.Strict ? 93750000L << ((o.Scratch[4] >> 5) & 3) : 0);
                    if(o.ConvEnd == 0)
                    {
                        o.ConvEnd = now;
                    }
                    Settle(o, now);
                    o.State = o.ConvEnd != 0 ? OwBusy : OwOnes;
                }
                else if(b == 0xBE)
                {
                    Settle(o, now);
                    var need = 93750000L << ((o.Scratch[4] >> 5) & 3);
                    if(o.ConvFrom != 0 && now < o.ConvFrom + need && !o.ConvTold)       // told once; with timing: warn too, where the value is there
                    {
                        o.ConvTold = true;
                        this.Log(LogLevel.Warning, "chip setup: {0} lacks a finished conversion {1} of {2} ms", o.Name, (now - o.ConvFrom) / 1000000, (need + 999999) / 1000000);
                    }
                    o.Scratch[8] = Crc8(o.Scratch, 8);
                    Send(o, o.Scratch, 9);
                }
                else if(b == 0x4E)
                {
                    o.State = OwWrite;
                    o.RxLen = 0;
                }
                else if(b == 0xB4 || b == 0xB8 || b == 0x48)
                {
                    o.State = OwOnes;   // external power; recall and copy done at once
                }
                else
                {
                    o.State = OwIdle;
                }
                break;
            case OwWrite:
                o.Scratch[2 + o.RxLen++] = b;
                if(o.RxLen == 3)
                {
                    o.Scratch[4] = (byte)((o.Scratch[4] & 0x60) | 0x1F);   // only R1 R0 are writable
                    o.State = OwIdle;
                }
                break;
            }
        }

        private static void Settle(Pin o, long now)
        {
            if(o.ConvEnd != 0 && now >= o.ConvEnd)
            {
                var res = (o.Scratch[4] >> 5) & 3;   // 9..12 bits: the low 3..0 bits are undefined (0 here)
                var t = (ushort)((ushort)o.TempNext & (ushort)~((1 << (3 - res)) - 1));
                o.Scratch[0] = (byte)(t & 0xFF);
                o.Scratch[1] = (byte)(t >> 8);
                o.ConvEnd = 0;
            }
        }

        private static void Send(Pin o, byte[] d, int n)
        {
            Array.Copy(d, o.Tx, n);
            o.TxLen = n * 8;
            o.TxBit = 0;
            o.State = OwTx;
        }

        private static byte Crc8(byte[] d, int n)
        {
            byte crc = 0;
            for(var i = 0; i < n; i++)
            {
                var b = d[i];
                for(var k = 0; k < 8; k++)
                {
                    var mix = (crc ^ b) & 1;
                    crc >>= 1;
                    if(mix != 0)
                    {
                        crc ^= 0x8C;
                    }
                    b >>= 1;
                }
            }
            return crc;
        }

        private void Fire()
        {
            lock(sync)
            {
                var now = Now();
                var due = schedule.Where(s => s.Item1 <= now).OrderBy(s => s.Item1).ToList();
                schedule.RemoveAll(s => s.Item1 <= now);
                foreach(var s in due)
                {
                    Set(s.Item2, s.Item3);
                    if(pins[s.Item2].Half > 0)
                    {
                        schedule.Add(Tuple.Create(s.Item1 + pins[s.Item2].Half, s.Item2, !s.Item3));
                    }
                }
                Rearm(now);
            }
        }

        // Called with the lock held: the timer fires at the earliest scheduled level.
        private void Rearm(long now)
        {
            timer.Enabled = false;
            if(schedule.Count == 0)
            {
                return;
            }
            var next = schedule.Min(s => s.Item1);
            if(next <= now)
            {
                Fire();
                return;
            }
            timer.Value = 0;
            timer.Limit = (ulong)Math.Max(1, (next - now) * (long)Hz / 1000000000L);
            timer.Enabled = true;
        }

        private readonly List<Wires> wires = new List<Wires>();
        private readonly List<HandI2c> i2cs = new List<HandI2c>();

        private class HandI2c
        {
            public int Port, Sda, Scl, SdaWas = 1, SclWas = 1, Bits, In, Answer, Held, Pulses;
            public bool Active, First, Sends, Acked;
            // Not part of a snapshot: after Load it connects again
            [Transient] private TcpClient client;
            [Transient] private StreamReader reader;
            [Transient] private StreamWriter writer;

            public string Talk(string text, long now)
            {
                if(client == null)
                {
                    client = new TcpClient("127.0.0.1", Port) { NoDelay = true };
                    reader = new StreamReader(client.GetStream());
                    writer = new StreamWriter(client.GetStream()) { AutoFlush = true, NewLine = "\n" };
                }
                writer.WriteLine(text + " @" + now.ToString(CultureInfo.InvariantCulture));
                return reader.ReadLine() ?? "";
            }
        }

        private class Select
        {
            public int Input, Last = -1;
            public string Edges, Name;
            public bool Seen;
        }

        private class Wires
        {
            public int Port, Sck, Mosi, Miso, Sel = -1, Clk, Bits, In, Answer = 0xFF;
            public bool Late;
            public char Edge;
            public List<Select> Selects = new List<Select>();
            // Not part of a snapshot: after Load it connects again
            [Transient] private TcpClient client;
            [Transient] private StreamReader reader;
            [Transient] private StreamWriter writer;

            public void Ask(string text, long now)
            {
                if(client == null)
                {
                    client = new TcpClient("127.0.0.1", Port) { NoDelay = true };
                    reader = new StreamReader(client.GetStream());
                    writer = new StreamWriter(client.GetStream()) { AutoFlush = true, NewLine = "\n" };
                }
                writer.WriteLine(text + " @" + now.ToString(CultureInfo.InvariantCulture));
                if(text[0] == 'C')   // a select has no answer
                {
                    return;
                }
                var answer = reader.ReadLine();
                if(text[0] == 'R' || answer == null)
                {
                    return;
                }
                Answer = int.Parse(answer.Substring(0, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                Late = answer.EndsWith("1");
            }
        }

        private void Set(int i, bool level)
        {
            pins[i].Line = level ? 1 : 0;
            if(level && pins[i].OwArmed && pins[i].Output == 1 && pins[i].Odr == 0)
            {
                return;   // a DS18B20 lets go while the firmware still holds the line (a reset during a conversion): a port that took this level
            }             // as its own would not pass on the firmware's release. OwEdge gives it then.
            driving = true;
            try
            {
                Connections[i].Set(level);
            }
            finally
            {
                driving = false;
            }
        }

        private long Now()
        {
            // A clock-source counter is current to the instruction inside a bus access; the machine's elapsed
            // time only moves at sync points.
            return (long)clock.Value * (long)(1000000000UL / Hz);
        }

        private void Event(string kind, int i, long ns)
        {
            if(log == null)   // after Load (S3-02 hibernation): the same file, appended to
            {
                log = new StreamWriter(path, true) { AutoFlush = true };
            }
            log.WriteLine(string.Format(CultureInfo.InvariantCulture, "{0} {1} {2:F9}", kind, i, ns / 1e9));
        }

        private static byte[] HexBytes(string hex)
        {
            var b = new byte[Math.Max(8, hex.Length / 2)];
            for(var k = 0; k + 1 < hex.Length; k += 2)
            {
                b[k / 2] = byte.Parse(hex.Substring(k, 2), NumberStyles.HexNumber);
            }
            return b;
        }

        private const ulong Hz = 10000000;   // 100 ns steps
        private const int OwIdle = 0, OwRom = 1, OwMatch = 2, OwFunc = 3, OwTx = 4, OwWrite = 5, OwBusy = 6, OwOnes = 7, OwSearch = 8;

        private class Pin
        {
            public int Out = -1, Odr = -1, Output = -1, Line = 1, PortPin;
            public bool WaveArmed, EchoArmed, OwArmed, Strict, HxArmed, TmArmed, TmFrame;
            public int TmDio = -1, TmClk = -1, TmClocks, TmClkWas = 1, TmDioWas = 1;
            public bool SrArmed, OnWires, OnI2c, WasHigh;
            public int KpSlot = -1;
            public int AmSlot = -1;
            public int SrClk = -1, SrQh = -1, SrShld = -1, SrData, SrReg, SrShldWas = -1, SrClkWas = -1;
            public int HxDout, HxPulses, HxGain;
            public long HxPeriod, HxSettle, HxT0, HxReady;
            public int[] HxCode = new int[3];
            public long Half, MinLow, LowSince, MinHigh, HighSince, EchoDelay, EchoWidth, Fall, ConvEnd, ConvFrom;
            public bool ConvTold;
            public string Name = "";
            public long[] Wave;
            public int NBits, EchoPin, State, BitCount, Cur, NBytes, RxLen, TxLen, TxBit;
            public byte[] Bits, Rom = new byte[8], Scratch = new byte[9], Tx = new byte[9], Rx = new byte[8];
            public short TempNext;
        }

        private readonly IMachine machine;
        private readonly string path;
        [Transient]
        private StreamWriter log;
        private readonly Pin[] pins;
        private readonly LimitTimer timer, clock;
        private readonly List<Tuple<long, int, bool>> schedule = new List<Tuple<long, int, bool>>();
        private readonly object sync = new object();
        private bool driving;
        private readonly Dictionary<IBusPeripheral, Port> ports = new Dictionary<IBusPeripheral, Port>();

        private class Keypad
        {
            public int[] Rows, Cols;
            public ulong Pressed;
            public readonly Dictionary<int, bool> Want = new Dictionary<int, bool>();
        }

        private readonly Keypad[] keypads = new Keypad[2];

        private class Amux
        {
            public int[] Sel;
            public double[] Volts;
            public object Adc;
            public System.Reflection.MethodInfo Set;
            public int Channel, Last = -1;
        }

        private readonly Amux[] amuxes = new Amux[2];

        private class Port
        {
            public uint Otyper;
            public readonly List<int> Inputs = new List<int>();
        }
    }
}
