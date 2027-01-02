// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: SERCOM0 to SERCOM5 of the SAM D21 as a UART, as an SPI master or as an I2C master, by CTRLA.MODE (data sheet, chapters 24 to 27). A part of Samd21.cs: renode.py adds it there.
// Every byte takes its time. UART: arithmetic and fractional baud rates, 5 to 9 bits, parity, two stop bits, RTS and CTS, an RS-485 transceiver, waking. SPI: 8 and 9 bits, its own
// slave select (MSSEN). I2C: smart mode, both stretch modes, quick command, LEN for the DMA, the SCL low time-out. Not modelled: slaves, LIN, IrDA, collision detection, synchronous
// UART, auto-baud, high speed and 10-bit addresses.
namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    using System;
    using System.Collections.Generic;
    using System.Linq;
    using Antmicro.Renode.Core;
    using Antmicro.Renode.Core.Structure;
    using Antmicro.Renode.Logging;
    using Antmicro.Renode.Peripherals.Bus;
    using Antmicro.Renode.Peripherals.I2C;
    using Antmicro.Renode.Peripherals.SPI;
    using Antmicro.Renode.Peripherals.Timers;
    using Antmicro.Renode.Peripherals.UART;
    using Antmicro.Renode.Time;

    public class SimoraSamSercom : UARTBase, IPeripheralContainer<ISPIPeripheral, NullRegistrationPoint>, IPeripheralContainer<II2CPeripheral, NumberRegistrationPoint<int>>, IBytePeripheral, IWordPeripheral, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraSamSercom(IMachine machine, SimoraSamSys sys, int number) : base(machine)
        {
            this.machine = machine;
            this.sys = sys;
            this.number = number;
            unit = "SERCOM" + number;
            IRQ = new GPIO();
            registers = new SimoraSamRegs(Read, Write, 0, 4, 4, 4, 0xC, 4, 0x14, 1, 0x16, 1, 0x18, 1, 0x1A, 2, 0x1C, 4, 0x24, 4, 0x28, 2, 0x30, 1);
            tx = Clock("simora-samd21-tx", Sent);
            rx = Clock("simora-samd21-rx", Arrived);
            bus = Clock("simora-samd21-spi", Shifted);
            line = Clock("simora-samd21-i2c", () => { line.Enabled = false; var d = then; then = null; if(d != null) { d(); } if(then == null && after != null) { d = after; after = null; d(); } Update(); });
            sys.ClocksChanged += () => { Next(); Update(); };
            sys.PinsChanged += () => { Rts(); Select(); };
            sys.PinChanged += (port, pin) => { if(mode == Uart && Flow && sys.Carries(unit + ".3", port, pin)) { Next(); Update(); } };
            sys.Requests[1 + 2 * number] = () => On && (mode == Master ? slaveOnBus : fifo.Count > 0);
            sys.Requests[2 + 2 * number] = () => On && (mode == Master ? masterOnBus && owner && !reading && !nack : Empty);
            Clear();
        }

        public long Size { get { return 0x400; } }
        public GPIO IRQ { get; private set; }
        public override Bits StopBits { get { return (ctrlb & 0x40) != 0 ? Bits.Two : Bits.One; } }
        public override Parity ParityBit { get { return !HasParity ? Parity.None : (ctrlb & 0x2000) != 0 ? Parity.Odd : Parity.Even; } }
        public override uint BaudRate { get { return (uint)Math.Round(Rate()); } }

        public byte ReadByte(long offset) { return (byte)registers.Read(offset, 1); }
        public ushort ReadWord(long offset) { return (ushort)registers.Read(offset, 2); }
        public uint ReadDoubleWord(long offset) { return registers.Read(offset, 4); }
        public void WriteByte(long offset, byte value) { registers.Write(offset, 1, value); }
        public void WriteWord(long offset, ushort value) { registers.Write(offset, 2, value); }
        public void WriteDoubleWord(long offset, uint value) { registers.Write(offset, 4, value); }

        public override void Reset()
        {
            base.Reset();
            wire.Clear();
            if(part != null) { part.Reset(); }
            foreach(var slave in slaves.Values) { slave.Reset(); }
            Clear();
        }

        // --- what is around the unit (renode.py) ---

        public void OtherRate(double hz) { far = new SimoraOtherSide(machine, this, hz); }
        public void Transceiver(string port, int pin) { rs485 = new SimoraTransceiver(machine, this, port, pin); }

        public ulong BusHz()
        {
            var hz = sys.Gclk(Id, this);
            if(mode == Spi) { return (ulong)Math.Round(hz / (2 * ((baud & 0xFF) + 1))); }
            uint high = baud & 0xFF, low = (baud >> 8 & 0xFF) == 0 ? high : baud >> 8 & 0xFF;
            return hz == 0 ? 0 : (ulong)Math.Round(hz / (10 + high + low + hz * Rise));
        }

        public int SpiMode() { return ((ctrla >> 29 & 1) != 0 ? 2 : 0) | ((ctrla >> 28 & 1) != 0 ? 1 : 0); }

        public Func<bool> BusHeld { get; set; }              // I2cHold.cs
        public Func<int, int, int, int> Room { get; set; }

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

        private uint Read(int at)
        {
            if(!sys.Clocked(this, 'C', 2 + number)) { return 0; }
            switch(at)
            {
            case 0x00: return ctrla;
            case 0x04: return ctrlb & ~0x30000u | (mode == Master ? 0 : ctrlb & 0x30000);
            case 0x0C: return baud;
            case 0x14: case 0x16: return inten;
            case 0x18: return Flags();
            case 0x1A: return mode == Master ? Status() : status | (fifo.Count > 0 ? fifo.Peek() >> 16 : 0) | (mode == Uart && Flow && sys.InputHigh(unit + ".3") ? 8u : 0);
            case 0x1C: return waits != 0 && sys.Gclk(Id, this) == 0 ? waits : 0;             // no generic clock: it never gets through
            case 0x24: return address;
            case 0x28: return TakeData();
            default: return 0;
            }
        }

        private void Write(int at, uint value, uint mask)
        {
            if(!sys.Clocked(this, 'C', 2 + number)) { return; }
            if(waits != 0 && sys.Gclk(Id) > 0) { waits = 0; }
            switch(at)
            {
            case 0x00: Control(value, mask); break;
            case 0x04:
                if(mode == Master)
                {
                    ctrlb = Merge(ctrlb, value, mask & 0x40300);
                    if((value >> 16 & 3) != 0) { Command(value >> 16 & 3); }
                    break;
                }
                ctrlb = Merge(ctrlb, value, On ? mask & 0x30000 : mask);                     // the rest is enable-protected
                if((ctrlb & 0x20000) == 0) { fifo.Clear(); }
                Next();
                break;
            case 0x0C:
                if(On) { sys.Lacks(this, "text BAUD is written while the unit is enabled: ignored"); return; }
                baud = Merge(baud, value, mask);
                break;
            case 0x14: inten &= ~value; break;
            case 0x16: inten |= value; break;
            case 0x18:
                if(mode == Master)
                {
                    masterOnBus &= (value & 1) == 0;
                    slaveOnBus &= (value & 2) == 0;
                }
                if((value & 2) != 0) { done = false; }
                extra &= ~(value & 0xB8);
                break;
            case 0x1A:
                if(mode == Master)
                {
                    if((mask & 0xFF) != 0 && (value >> 4 & 3) == 1 && On) { owner = false; known = true; if(after != null && then == null) { var d = after; after = null; d(); } }
                    i2cStatus &= ~(value & 0x743);
                }
                else { status &= ~value; }
                break;
            case 0x24:
                address = Merge(address, value, mask);
                if(mode == Master) { Address(); }
                break;
            case 0x28: GiveData(value & (mask >> 8 != 0 ? 0x1FFu : 0xFFu)); break;
            }
            Update();
        }

        private void Control(uint value, uint mask)
        {
            if((value & 1) != 0)
            {
                Clear();                       // also without the generic clock: Arduino's SPI library waits for it before it gives the SERCOM its clock
                return;
            }
            var was = ctrla;
            var on = (Merge(ctrla, value, mask) & 2) != 0;
            ctrla = Merge(ctrla, value, On ? mask & 0x82 : mask);                            // all but ENABLE and RUNSTDBY is enable-protected
            if((was & 2) == (ctrla & 2)) { return; }
            waits = 2;
            if(!on)
            {
                if(mode == Master && owner) { Finish(); }
                line.Enabled = bus.Enabled = false;
                then = after = null;
                known = masterOnBus = slaveOnBus = busy = halted = false;
                fifo.Clear();
                sys.OnI2c(unit, false);
                return;
            }
            mode = (int)(ctrla >> 2 & 7);
            sys.OnI2c(unit, mode == Master || mode == 4);
            if(mode == Uart)
            {
                if((ctrla >> 24 & 0xF) > 1) { sys.Once(unit + ": LIN and auto-baud frames (CTRLA.FORM) are not modelled"); }
                if((ctrla >> 28 & 1) != 0) { sys.Once(unit + ": a synchronous UART (CTRLA.CMODE) is not modelled"); }
                if((ctrlb & 0x500) != 0) { sys.Once(unit + ": IrDA and collision detection are not modelled"); }
            }
            else if(mode == Master)
            {
                if((ctrla >> 24 & 3) == 2) { sys.Once(unit + ": I2C at 3.4 MHz (CTRLA.SPEED) is not modelled"); }
                known = (ctrla >> 28 & 3) != 0;                                              // INACTOUT makes an unknown bus idle
            }
            else if(mode != Spi) { sys.Once(unit + ": CTRLA.MODE " + mode + " (a slave, or a UART with an outer clock) is not modelled"); }
            done = false;
            Select();
            Next();
        }

        private uint Flags()
        {
            if(mode == Master) { return (masterOnBus ? 1u : 0) | (slaveOnBus ? 2u : 0) | extra & 0x80; }
            return (Empty ? 1u : 0) | (done ? 2u : 0) | (fifo.Count > 0 ? 4u : 0) | extra;
        }

        private bool Empty { get { return On && !waiting && (mode == Spi || (ctrlb & 0x10000) != 0); } }       // DRE
        private bool On { get { return (ctrla & 2) != 0; } }
        private int Id { get { return 0x14 + number; } }

        private uint TakeData()
        {
            if(mode == Master)
            {
                if(slaveOnBus && ((ctrlb & 0x100) != 0 || LengthOn)) { Go(Answer() ? 9 : 1, Answer() ? (Action)Received : LengthOn ? Stopped : (Action)(() => { })); slaveOnBus = false; }
                Update();
                return data;
            }
            var value = fifo.Count > 0 ? fifo.Dequeue() & 0x1FF : 0;
            Rts();
            Update();
            return value;
        }

        private void GiveData(uint value)
        {
            if(mode == Master) { if(On) { Send(value & 0xFF); } return; }
            if(!On || (mode == Uart && (ctrlb & 0x10000) == 0)) { sys.Lacks(this, mode == Uart && On ? "CTRLB.TXEN" : "CTRLA.ENABLE"); return; }
            if(waiting) { sys.Lacks(this, "text DATA is written while DRE is 0: a byte is lost"); }
            hold = value;
            waiting = true;
            done = false;
            Next();
        }

        private void Next()          // from DATA into the shift register
        {
            if(!On || !waiting || busy) { return; }
            if(mode == Spi)
            {
                var hz = BusHz();
                if(hz == 0) { return; }
                shift = hold;
                waiting = false;
                busy = true;
                Select();
                Run(bus, 8 + (ctrlb & 1), hz);
            }
            else if(mode == Uart)
            {
                if(Rate() < 1) { return; }
                if(Flow && sys.InputHigh(unit + ".3")) { return; }
                shift = hold;
                waiting = false;
                busy = true;
                sys.Sync();
                if(rs485 != null) { rs485.Begin(false, Rate()); }
                Run(tx, FrameBits, Rate());
            }
        }

        // --- SPI ---

        private void Shifted()
        {
            bus.Enabled = false;
            if(!busy) { return; }
            busy = false;
            var mosi = new[] { 0, 2, 3, 0 }[ctrla >> 16 & 3];
            var sck = new[] { 1, 3, 1, 3 }[ctrla >> 16 & 3];
            var miso = ctrla >> 20 & 3;
            var receives = (ctrlb & 0x20000) != 0;
            var lacks = string.Join(" ", new[] { Tuple.Create("SCK", sck), Tuple.Create("MOSI", mosi), Tuple.Create("MISO", (int)miso) }
                .Where(l => (l.Item1 != "MISO" || receives) && !sys.HasPin(unit + "." + l.Item2)).Select(l => l.Item1));
            if(lacks != "") { sys.Lacks(this, lacks); }
            var low = (ctrla >> 30 & 1) != 0;                                                // DORD: the low bit first
            var sent = lacks.Contains("MOSI") ? (byte)0xFF : low ? Turn((byte)shift) : (byte)shift;
            uint got = part == null || lacks.Contains("SCK") ? (byte)0xFF : part.Transmit(sent);
            if(lacks.Contains("MISO")) { got = 0xFF; }
            if(low) { got = Turn((byte)got); }
            if(receives) { Keep(got); }
            if(!waiting) { done = true; }
            Select();
            Next();
            Update();
        }

        private static byte Turn(byte b)
        {
            var r = 0;
            for(var i = 0; i < 8; i++) { r = r << 1 | b >> i & 1; }
            return (byte)r;
        }

        private void Select()        // MSSEN: the unit's own slave select
        {
            if(mode == Spi && On && (ctrlb & 0x2000) != 0) { sys.Drive(unit + "." + new[] { 2, 1, 2, 1 }[ctrla >> 16 & 3], !busy); }
        }

        private void Keep(uint value)
        {
            if(fifo.Count >= 2)
            {
                status |= 4;                                                                 // BUFOVF; the UART raises ERROR too
                extra |= 0x80;
                sys.Lacks(this, "text a byte was lost: nobody read DATA in time (BUFOVF)");
                return;
            }
            fifo.Enqueue(value);
        }

        // --- UART ---

        private double Rate()
        {
            var hz = sys.Gclk(Id, On ? this : null);
            if(sys.Down && (ctrla & 0x80) == 0) { return 0; }
            var b = baud & 0xFFFF;
            switch(ctrla >> 13 & 7)
            {
            case 0: return hz / 16 * (1 - b / 65536.0);
            case 1: return hz / 16 / Math.Max(1, (b & 0x1FFF) + (b >> 13) / 8.0);
            case 2: return hz / 8 * (1 - b / 65536.0);
            case 3: return hz / 8 / Math.Max(1, (b & 0x1FFF) + (b >> 13) / 8.0);
            default: return hz / 3 * (1 - b / 65536.0);
            }
        }

        private int DataBits { get { var c = (int)(ctrlb & 7); return c == 0 ? 8 : c == 1 ? 9 : c; } }
        private bool HasParity { get { return (ctrla >> 24 & 0xF) == 1; } }
        private double FrameBits { get { return 1 + DataBits + (HasParity ? 1 : 0) + ((ctrlb & 0x40) != 0 ? 2 : 1); } }
        private bool Flow { get { return (ctrla >> 16 & 3) == 2; } }
        private uint RxPad { get { return ctrla >> 20 & 3; } }

        protected override void CharWritten()      // a byte of the console or a service
        {
            byte value;
            while(TryGetCharacter(out value)) { wire.Enqueue(value); }
            if(!rx.Enabled) { Hear(); }
        }

        protected override void QueueEmptied() { }

        private void Hear()
        {
            if(wire.Count == 0 || pausing) { return; }
            if(rs485 != null && rs485.Wait > 0)    // who answers on RS-485 leaves 3.5 characters of silence
            {
                pausing = true;
                machine.ScheduleAction(TimeInterval.FromSeconds(rs485.Wait), _ => { pausing = false; if(!rx.Enabled) { Hear(); } });
                return;
            }
            var rate = mode == Uart && On ? Rate() : 0;
            if(rate < 1)
            {
                if(sys.Down) { sys.Lacks(this, "text something came while the chip sleeps: it is lost"); }
                rate = far != null ? far.Rate : 115200;
                deaf = true;
            }
            Run(rx, FrameBits, rate);
        }

        private void Arrived()
        {
            rx.Enabled = false;
            if(wire.Count == 0) { return; }
            uint value = wire.Dequeue();
            var was = deaf;
            deaf = false;
            if(wire.Count > 0) { Hear(); }
            if(was || mode != Uart || !On || (ctrlb & 0x20000) == 0) { return; }
            if(!sys.HasPin(unit + "." + RxPad)) { sys.Lacks(this, "RXD"); return; }
            if(rs485 != null && !rs485.Hears(false)) { return; }
            uint wrong = 0;
            if(far != null)
            {
                var heard = far.Hear(value, DataBits, Rate(), false);
                if(heard.Count == 0) { return; }
                value = heard[0].Item1;
                if(!heard[0].Item2) { wrong = 2; }                                           // FERR
            }
            if(wrong != 0) { extra |= 0x80; }
            Keep(value & (1u << DataBits) - 1 | wrong << 16);
            Rts();
            Update();
        }

        private void Sent()
        {
            tx.Enabled = false;
            if(!busy) { return; }
            busy = false;
            if(!waiting) { done = true; }
            var value = shift & 0xFF;
            var goes = sys.HasPin(unit + "." + ((ctrla >> 16 & 3) == 1 ? 2 : 0));
            if(!goes) { sys.Lacks(this, "TXD"); }
            if(rs485 != null) { goes &= rs485.End(ref value, Math.Min(8, DataBits), FrameBits); }
            if(goes && far == null) { TransmitCharacter((byte)value); }
            else if(goes) { foreach(var heard in far.Hear(value, Math.Min(8, DataBits), Rate(), true)) { if(heard.Item2) { TransmitCharacter((byte)heard.Item1); } } }
            Next();
            Update();
        }

        private void Rts() { if(mode == Uart && Flow) { sys.Drive(unit + ".2", !On || fifo.Count >= 2); } }

        // --- I2C master (27.6.2.6) ---

        private uint Status()
        {
            return i2cStatus | (nack ? 4u : 0) | (!known ? 0u : owner ? 0x20u : Held ? 0x30u : 0x10u) | (owner && (masterOnBus || slaveOnBus) ? 0x80u : 0);
        }

        private bool Held { get { return BusHeld != null && BusHeld(); } }
        private bool LengthOn { get { return (address >> 13 & 1) != 0; } }

        private void Address()
        {
            if(!On) { return; }
            masterOnBus = slaveOnBus = false;
            i2cStatus = 0;
            if((address & 0xC000) != 0) { sys.Once(unit + ": 10-bit addresses and high speed (ADDR) are not modelled"); }
            if(!known) { sys.Lacks(this, "text the bus state is unknown: nothing is sent before STATUS.BUSSTATE is set to idle"); after = Start; return; }
            if(then != null) { after = Start; return; }
            Start();
        }

        private void Start()
        {
            if(owner) { if(!Halts()) { Flush(); Go(10, Addressed); } return; }
            if(Held) { resume = Start; return; }                                            // SDA is low: the bus is busy
            owner = true;
            Go(10, Addressed);
        }

        private void Addressed()
        {
            II2CPeripheral found = null;
            slave = (int)(address >> 1 & 0x7F);
            reading = (address & 1) != 0;
            var lacks = string.Join(" ", new[] { Tuple.Create("SCL", 1), Tuple.Create("SDA", 0) }.Where(l => !sys.HasPin(unit + "." + l.Item2)).Select(l => l.Item1));
            if(lacks != "") { sys.Lacks(this, lacks); }
            else if(!slaves.TryGetValue(slave, out found)) { Nobody(slave); }
            else if(!Accepts(found)) { found = null; }
            target = found;
            nack = found == null;
            moved = 0;
            if(target != null && Room != null) { Room(slave, 0, 0); }
            if(nack) { masterOnBus = true; if(LengthOn) { Go(1, Stopped); } return; }
            if(reading) { Go(8, Received); } else { masterOnBus = true; }
        }

        private bool Accepts(II2CPeripheral slave)
        {
            var ask = slave.GetType().GetMethod(reading ? "AcceptsRead" : "AcceptsWrite");
            return ask == null || (bool)ask.Invoke(slave, null);
        }

        private void Received()
        {
            if(Halts(Received)) { return; }
            var got = target == null ? new byte[0] : target.Read(1);
            data = got.Length > 0 ? got[0] : 0xFFu;
            moved++;
            slaveOnBus = true;
        }

        private bool Answer()        // ACK for the byte that came, and so another one
        {
            return LengthOn ? moved < (address >> 16 & 0xFF) : (ctrlb & 0x40000) == 0;
        }

        private void Send(uint value)
        {
            data = value;
            masterOnBus = false;
            if(!owner || reading) { sys.Lacks(this, "text DATA is written without an address before it"); return; }
            Action sent = null;
            sent = () =>
            {
                if(Halts(sent)) { return; }
                moved++;
                nack = target == null;
                if(target != null)
                {
                    pending.Add((byte)value);
                    var refuses = target.GetType().GetMethod("Refuses");
                    nack = refuses != null && (bool)refuses.Invoke(target, new object[] { pending });
                }
                masterOnBus = true;
                if(LengthOn && moved >= (address >> 16 & 0xFF)) { Go(1, Stopped); }
            };
            Go(9, sent);
        }

        private void Command(uint command)
        {
            if(!On || !owner) { return; }
            var got = slaveOnBus;
            masterOnBus = slaveOnBus = false;
            var bits = got ? 1 : 0;                                                          // the answer to the last byte comes first
            if(command == 1) { Go(10 + bits, () => { if(!Halts(Start)) { Flush(); Addressed(); } }); }
            else if(command == 2) { if(reading) { Go(9, Received); } }
            else if(then != null) { after = () => Go(1, Stopped); }
            else { Go(1 + bits, Stopped); }
        }

        private void Stopped()
        {
            if(Halts(Stopped)) { return; }
            Finish();
        }

        // I2cHold.cs: the part holds SCL from here on; goes on at StopSeen, or the time-out ends the transfer (LOWTOUTEN, 25 to 35 ms)
        private bool Halts(Action retry = null)
        {
            if(!owner || target == null || Room == null || Room(slave, moved, 1) != 0) { return false; }
            resume = retry ?? Start;
            halted = true;
            if((ctrla >> 30 & 1) != 0)
            {
                var turn = ++turns;
                machine.ScheduleAction(TimeInterval.FromMilliseconds(30), _ =>
                {
                    if(!halted || turn != turns) { return; }
                    halted = false;
                    resume = null;
                    i2cStatus |= 0x41;
                    extra |= 0x80;
                    masterOnBus = true;
                    Finish();
                    Update();
                });
            }
            return true;
        }

        public void StopSeen()
        {
            halted = false;
            turns++;
            var go = resume;
            resume = null;
            if(go == null) { return; }
            go();
            Update();
        }

        private void Nobody(int at)
        {
            if(nobody[at]) { return; }
            nobody[at] = true;
            this.Log(LogLevel.Warning, "nobody at I2C address 0x{0:X2}", at);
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

        private void Go(int bits, Action next)
        {
            var hz = BusHz();
            then = next;
            if(hz == 0) { return; }
            Run(line, bits, hz);
        }

        // --- the rest ---

        private void Update()
        {
            sys.Ask();
            IRQ.Set((Flags() & inten) != 0);
        }

        private static uint Merge(uint old, uint value, uint mask) { return (old & ~mask) | (value & mask); }

        private void Run(LimitTimer timer, double bits, double rate)
        {
            timer.Limit = (ulong)Math.Max(1, Math.Round(bits * 48e6 / rate));
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action reached)
        {
            var timer = new LimitTimer(machine.ClockSource, 48000000, this, name, 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += reached;
            return timer;
        }

        private void Clear()
        {
            foreach(var t in new[] { tx, rx, bus, line }) { t.Reset(); t.EventEnabled = true; }
            if(owner) { Finish(); }
            sys.OnI2c(unit, false);
            ctrla = ctrlb = baud = inten = status = extra = address = data = hold = shift = waits = i2cStatus = 0;
            mode = 0;
            waiting = busy = done = known = owner = reading = nack = masterOnBus = slaveOnBus = halted = deaf = false;
            then = after = resume = null;
            turns++;
            pending.Clear();
            fifo.Clear();
            IRQ.Set(false);
        }

        private const int Uart = 1, Spi = 3, Master = 5;
        private const double Rise = 125e-9;                                                  // T_RISE of an ordinary bus with 4.7 kOhm
        private readonly IMachine machine;
        private readonly SimoraSamSys sys;
        private readonly SimoraSamRegs registers;
        private readonly int number;
        private readonly string unit;
        private readonly LimitTimer tx, rx, bus, line;
        private readonly Queue<uint> fifo = new Queue<uint>();                               // bits 16 and 17: PERR, FERR
        private readonly Queue<byte> wire = new Queue<byte>();
        private readonly Dictionary<int, II2CPeripheral> slaves = new Dictionary<int, II2CPeripheral>();
        private readonly List<byte> pending = new List<byte>();
        private readonly bool[] nobody = new bool[128];
        private ISPIPeripheral part;
        private II2CPeripheral target;
        private SimoraOtherSide far;
        private SimoraTransceiver rs485;
        private Action then, after, resume;
        private uint ctrla, ctrlb, baud, inten, status, extra, address, data, hold, shift, waits, i2cStatus;
        private int mode, slave, moved, turns;
        private bool waiting, busy, done, known, owner, reading, nack, masterOnBus, slaveOnBus, halted, deaf, pausing;
    }
}
