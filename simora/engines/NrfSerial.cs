// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the nRF52840's serial units for Renode, from the nRF52840 Product Specification v1.1 (chapters 6.24 SPI, 6.25
// SPIM, 6.30 TWI, 6.31 TWIM). Loaded with `include @NrfSerial.cs`; renode.py puts them in the platform:
//   spi0: SPI.SimoraNrfSpiBus @ sysbus 0xDFFE0000                     (where SPI parts attach; no registers)
//   i2c0: I2C.SimoraNrfSerial @ sysbus 0x40003000 { spi: spi0 }       (and I2C parts here; ENABLE chooses the master)
//       -> nvic@3
//   serial2: I2C.SimoraNrfSerial @ sysbus 0x40023000 { spi: spi2; twi: false }
// Why: Renode has the TWI without DMA, one SPIM and no unit that can be both.
//
// I2C runs byte by byte in virtual time at the set frequency (9 clocks a byte, START and STOP times of the specification),
// so STOP, SUSPEND, LASTTX and LASTRX fall where the chip has them. The address phase asks the part (AcceptsRead,
// AcceptsWrite: SocketI2C.cs), a refusal sets ANACK and the master waits for STOP. A STOP while suspended waits for
// RESUME. SPIM transfers take bytes x 8 clocks and end with one event. EasyDMA reaches the data RAM only: a buffer in
// flash is an error in the log and goes out as zeros (the chip: undefined, "may result in a HardFault").
// Not modelled: the slave modes, clock stretching by a part, SPIM3's CSN and DCX pins,
// bus time between STOP and the next START, pins shared between units.
// Set-up (Strict; off with the board's `lenient: true`): a task needs ENABLE, a transfer its PSEL pins, and SPIM also the
// GPIO direction of SCK and MOSI as output and MISO as input, as the specification demands before the unit is enabled. For
// TWIM it demands the GPIO settings only for the time the unit is off, so they are not asked here. What is missing goes to
// the log as "chip setup: i2c0 lacks SCL" (as in ChipSetup.cs) and from there to the report.
using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.Structure;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Miscellaneous;
using Antmicro.Renode.Peripherals.SPI;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.SPI
{
    public class SimoraNrfSpiBus : NullRegistrationPointPeripheralContainer<ISPIPeripheral>, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNrfSpiBus(IMachine machine) : base(machine) { }
        public long Size { get { return 0x1000; } }
        public ISPIPeripheral Part { get { return RegisteredPeripheral; } }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public override void Reset() { }
    }
}

namespace Antmicro.Renode.Peripherals.I2C
{
    public class SimoraNrfSerial : SimpleContainer<II2CPeripheral>, IDoubleWordPeripheral, IKnownSize, INRFEventProvider
    {
        public SimoraNrfSerial(IMachine machine, SPI.SimoraNrfSpiBus spi, bool twi = true, bool fast = false) : base(machine)
        {
            this.machine = machine;
            bus = machine.SystemBus;
            this.spi = spi;
            this.twi = twi;
            this.fast = fast;
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, TicksPerSecond, this, "simora-nrf-serial", 1, Direction.Descending,
                                   false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += Elapsed;
            Reset();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public bool Strict { get; set; } = true;
        public Func<bool> BusHeld { get; set; }          // I2cHold.cs: a part holds SDA low
        public Func<int, int, int, int> Room { get; set; }   // I2cHold.cs: of the next bytes of a part, how many move before it holds SCL
        public event Action<uint> EventTriggered;

        public override void Reset()
        {
            timer.Enabled = false;
            Array.Clear(regs, 0, regs.Length);
            foreach(var o in new[] { 0x508, 0x50C, 0x510, 0x514, 0x568, 0x56C })
            {
                regs[o / 4] = 0xFFFFFFFF;                // PSEL: disconnected
            }
            regs[Frequency / 4] = 0x04000000;
            events = inten = 0;
            Release();
            IRQ.Unset();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset < 0x100)
            {
                return 0;
            }
            if(offset < 0x180)
            {
                return events >> (int)((offset - 0x100) / 4) & 1;
            }
            switch(offset)
            {
            case 0x300: case 0x304: case 0x308: return inten;
            case RxdByte: return ReadRxd();
            default: return offset < Size ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 0x100)
            {
                if((value & 1) != 0)
                {
                    Task(offset);
                }
                return;
            }
            if(offset < 0x180)
            {
                var bit = 1u << (int)((offset - 0x100) / 4);
                events = value == 0 ? events & ~bit : events | bit;
                UpdateIrq();
                return;
            }
            switch(offset)
            {
            case 0x300: inten = value; UpdateIrq(); break;
            case 0x304: inten |= value; UpdateIrq(); break;
            case 0x308: inten &= ~value; UpdateIrq(); break;
            case ErrorSrc: regs[ErrorSrc / 4] &= ~value; break;
            case Enable: WriteEnable(value & 0xF); break;
            case RxAmount: case TxAmount: case RxdByte: break;
            case TxdByte:
                regs[TxdByte / 4] = value & 0xFF;
                WriteTxd((byte)value);
                break;
            default:
                if(offset < Size)
                {
                    regs[offset / 4] = value;
                }
                break;
            }
        }

        private void WriteEnable(uint value)
        {
            var known = value == Off || (spi != null && (value == Spi || value == Spim)) || (twi && (value == Twi || value == Twim));
            if(!known)
            {
                this.Log(LogLevel.Error, "ENABLE = {0}: a mode this unit does not have or Simora does not model", value);
                value = Off;
            }
            if(value != mode && step != Step.Idle && step != Step.Held && step != Step.Halted)
            {
                this.Log(LogLevel.Warning, "ENABLE written during a transfer");
            }
            mode = value;
            regs[Enable / 4] = value;
            timer.Enabled = false;
            Release();
        }

        private void Task(long offset)
        {
            if(mode == Off)
            {
                this.Log(LogLevel.Warning, "task 0x{0:X} on a disabled unit", offset);
                Lacks((offset <= 0x008 || offset == 0x01C || offset == 0x020) ? "ENABLE" : "", "i2c");
                return;
            }
            if(mode == Spi)
            {
                return;                                  // the SPI without DMA has no tasks
            }
            if(mode == Spim)
            {
                switch(offset)
                {
                case 0x10: StartSpim(); break;
                case 0x14: StopSpim(); break;
                case 0x1C: case 0x20: this.Log(LogLevel.Warning, "SPIM SUSPEND and RESUME are not modelled"); break;
                }
                return;
            }
            switch(offset)
            {
            case 0x00: case 0x08:
                if(step == Step.Stopping || stopNext)
                {
                    this.Log(LogLevel.Error, "START before STOPPED: ignored (6.31: not allowed)");
                    return;
                }
                startNext = offset == 0 ? Start.Rx : Start.Tx;
                break;
            case 0x14: stopNext = true; break;
            case 0x1C: suspendNext = true; break;
            case 0x20:
                if(step == Step.Suspended)
                {
                    step = Step.Held;
                }
                suspendNext = false;
                break;
            default: return;
            }
            if(step == Step.Idle)
            {
                if(startNext != Start.None)
                {
                    BeginStart();
                }
                else if(stopNext)                        // nothing to stop; the specification does not say, STOPPED comes
                {
                    stopNext = false;
                    Raise(1);
                }
                suspendNext = false;
            }
            else if(step == Step.Held)
            {
                Boundary();
            }
        }

        // ---- TWI and TWIM ----

        // I2cHold.cs: SDA rose while SCL was high, which is a STOP.
        public void StopSeen()
        {
            if(step == Step.Blocked)
            {
                step = Step.Idle;
                BeginStart();
            }
            else if(step == Step.Halted)
            {
                step = Step.Held;
                Boundary();
            }
        }

        private void BeginStart()
        {
            if(step == Step.Idle && BusHeld != null && BusHeld())
            {
                step = Step.Blocked;                     // the specification does not say what TWI and TWIM do; here the START waits
                return;
            }
            Flush();                                     // a repeated START ends the write before it
            reading = startNext == Start.Rx;
            startNext = Start.None;
            rxd.Clear();
            index = 0;
            count = 0;
            if(mode == Twim)
            {
                pointer = regs[(reading ? RxPtr : TxPtr) / 4];
                count = (int)(regs[(reading ? RxMax : TxMax) / 4] & 0xFFFF);
                regs[(reading ? RxAmount : TxAmount) / 4] = 0;
                dmaOk = count == 0 || InRam(pointer, count);
                Raise(reading ? 19 : 20);                // RXSTARTED, TXSTARTED
            }
            step = Step.Address;
            Wait(1500 + 10 * BitNs);                     // tTWIM,START, the START condition, address and ACK
        }

        private bool Known(int address)
        {
            if(TryGetByAddress(address, out target))
            {
                return true;
            }
            Nobody(address);
            return false;
        }

        // An address that no part of the board has, told once: renode.py i2c_nobody()
        private void Nobody(int address)
        {
            if(!nobody[address & 0x7F])
            {
                nobody[address & 0x7F] = true;
                this.Log(LogLevel.Warning, "nobody at I2C address 0x{0:X2}", address & 0x7F);
            }
        }

        private readonly bool[] nobody = new bool[128];

        private void AddressDone()
        {
            var lacks = (Open(0x508) ? "SCL " : "") + (Open(0x50C) ? "SDA" : "");
            if(Lacks(lacks.Trim(), "i2c") != "" || !Known((int)(regs[Address / 4] & 0x7F))
               || !Accepts(target, reading ? "AcceptsRead" : "AcceptsWrite"))
            {
                target = null;
                regs[ErrorSrc / 4] |= 2;                 // ANACK
                refused = true;
                step = Step.Held;
                Raise(9);
                if(stopNext)
                {
                    Boundary();
                }
                return;
            }
            refused = false;
            moved = 0;
            if(Room != null) { Room((int)(regs[Address / 4] & 0x7F), 0, 0); }
            incoming = reading && mode == Twim && count > 0 ? target.Read(count) : null;
            step = Step.Held;
            Boundary();
        }

        // Between two bytes: what comes next on the bus. Without anything to do the master holds the clock.
        private void Boundary()
        {
            if(suspendNext)
            {
                suspendNext = false;
                step = Step.Suspended;
                Raise(18);
                return;
            }
            var more = !refused && (mode == Twim ? index < count : reading || txd.Count > 0);
            if((stopNext || more) && !refused && target != null && Room != null && Room((int)(regs[Address / 4] & 0x7F), moved, 1) == 0)
            {
                step = Step.Halted;                      // the part holds SCL: until StopSeen, or the unit is switched off; it has no time-out
                return;
            }
            if(stopNext)
            {
                stopNext = false;
                step = Step.Stopping;
                Wait(BitNs);
                return;
            }
            if(more && (startNext == Start.None || mode == Twim || !reading))
            {
                step = Step.Byte;
                Wait(9 * BitNs);
                if(mode == Twim && index == count - 1)
                {
                    LastByte();
                }
                return;
            }
            step = Step.Held;
            if(startNext != Start.None)
            {
                refused = false;
                BeginStart();
            }
        }

        private void LastByte()
        {
            var shorts = regs[Shorts / 4];
            if(reading)
            {
                if((shorts & 1u << 10) != 0) startNext = Start.Tx;
                if((shorts & 1u << 11) != 0) suspendNext = true;
                if((shorts & 1u << 12) != 0) stopNext = true;
                Raise(23);                               // LASTRX
            }
            else
            {
                if((shorts & 1u << 7) != 0) startNext = Start.Rx;
                if((shorts & 1u << 8) != 0) suspendNext = true;
                if((shorts & 1u << 9) != 0) stopNext = true;
                Raise(24);                               // LASTTX
            }
        }

        private void ByteDone()
        {
            step = Step.Held;
            moved++;
            if(mode == Twim)
            {
                if(reading)
                {
                    var b = incoming != null && index < incoming.Length ? incoming[index] : (byte)0xFF;
                    if(dmaOk)
                    {
                        bus.WriteByte(pointer + (ulong)index, b);
                    }
                }
                else
                {
                    written.Add(dmaOk ? bus.ReadByte(pointer + (ulong)index) : (byte)0);
                }
                Judge();
                index++;
                regs[(reading ? RxAmount : TxAmount) / 4] = (uint)index;
            }
            else
            {
                var shorts = regs[Shorts / 4];
                if((shorts & 1) != 0) suspendNext = true;            // BB_SUSPEND
                if((shorts & 2) != 0) stopNext = true;               // BB_STOP
                Raise(14);                                           // BB
                if(reading)
                {
                    if(rxd.Count > 0)
                    {
                        rxd.Clear();
                        regs[ErrorSrc / 4] |= 1;                     // OVERRUN
                        Raise(9);
                    }
                    var data = target.Read(1);
                    rxd.Enqueue(data.Length > 0 ? data[0] : (byte)0xFF);
                    Raise(2);                                        // RXDREADY
                }
                else
                {
                    written.Add(txd.Dequeue());
                    if(!Judge()) { Raise(7); }                       // TXDSENT
                }
            }
            Boundary();
        }

        private bool Judge()                              // a byte the part does not acknowledge: DNACK, and the master waits for STOP or a new start
        {
            if(reading || target == null || !Refuses(target, written)) { return false; }
            regs[ErrorSrc / 4] |= 4;
            refused = true;
            Raise(9);
            return true;
        }

        private void StopDone()
        {
            Flush();
            if(target != null)
            {
                target.FinishTransmission();
            }
            Release();
            Raise(1);
        }

        private void Flush()
        {
            if(target != null && written.Count > 0)
            {
                target.Write(written.ToArray());
            }
            written.Clear();
        }

        private static bool Refuses(II2CPeripheral part, List<byte> written)      // does it not acknowledge the last of these bytes? SocketI2C.cs
        {
            var ask = part.GetType().GetMethod("Refuses");
            return ask != null && (bool)ask.Invoke(part, new object[] { written });
        }

        private static bool Accepts(II2CPeripheral device, string name)
        {
            var method = device.GetType().GetMethod(name, Type.EmptyTypes);
            return method == null || (bool)method.Invoke(device, null);
        }

        // ---- SPI and SPIM ----

        private void StartSpim()
        {
            if(step != Step.Idle)
            {
                this.Log(LogLevel.Warning, "SPIM START during a transfer");
                return;
            }
            pointer = regs[RxPtr / 4];
            count = (int)(regs[RxMax / 4] & 0xFFFF);
            var from = regs[TxPtr / 4];
            var send = (int)(regs[TxMax / 4] & 0xFFFF);
            var bytes = send > 0 && InRam(from, send) ? bus.ReadBytes(from, send) : new byte[send];
            dmaOk = count == 0 || InRam(pointer, count);
            var length = Math.Max(send, count);
            var part = SpiPart();
            answer = new byte[count];
            for(var i = 0; i < length; i++)
            {
                var b = SpiByte(part, i < send ? bytes[i] : (byte)regs[Orc / 4]);
                if(i < count)
                {
                    answer[i] = b;
                }
            }
            sent = send;
            step = Step.Byte;
            Raise(19);                                   // STARTED
            Wait(1000 + (long)(length * 8 * 1e9 / SpiHz()));
        }

        private void SpimDone(int bytes)
        {
            step = Step.Idle;
            var got = Math.Min(bytes, count);
            if(got > 0 && dmaOk)
            {
                bus.WriteBytes(answer, pointer, got);
            }
            regs[RxAmount / 4] = (uint)got;
            regs[TxAmount / 4] = (uint)Math.Min(bytes, sent);
            if((regs[RxList / 4] & 1) != 0) regs[RxPtr / 4] += (uint)count;      // ArrayList: the next element
            if((regs[TxList / 4] & 1) != 0) regs[TxPtr / 4] += (uint)sent;
            Raise(8);                                    // ENDTX
            Raise(4);                                    // ENDRX
            Raise(6);                                    // END
            if((regs[Shorts / 4] & 1u << 17) != 0 && !stopNext)
            {
                StartSpim();
            }
        }

        private void StopSpim()
        {
            if(step == Step.Byte)
            {
                var length = Math.Max(sent, count);
                var left = (int)Math.Ceiling(timer.Value * SpiHz() / 8.0 / TicksPerSecond);
                timer.Enabled = false;
                stopNext = true;
                SpimDone(Math.Max(0, length - left));
                stopNext = false;
            }
            Raise(1);
        }

        private void WriteTxd(byte value)
        {
            if(mode == Spi)
            {
                if(txd.Count >= 2)
                {
                    this.Log(LogLevel.Warning, "SPI: TXD written with both buffers full, a byte is lost");
                    return;
                }
                txd.Enqueue(value);
                if(step == Step.Idle)
                {
                    step = Step.Byte;
                    Wait((long)(8e9 / SpiHz()));
                }
            }
            else if(mode == Twi)
            {
                txd.Clear();
                txd.Enqueue(value);
                if(step == Step.Held && !reading)
                {
                    Boundary();
                }
            }
        }

        private void SpiByteDone()
        {
            var part = SpiPart();
            var data = txd.Dequeue();
            var b = SpiByte(part, data);
            step = Step.Idle;
            rxd.Enqueue(b);
            if(txd.Count > 0)
            {
                step = Step.Byte;
                Wait((long)(8e9 / SpiHz()));
            }
            if(rxd.Count == 1)
            {
                Raise(2);                                // READY
            }
        }

        private uint ReadRxd()
        {
            if(rxd.Count > 0)
            {
                regs[RxdByte / 4] = rxd.Dequeue();
                if(mode == Spi && rxd.Count > 0)
                {
                    Raise(2);
                }
            }
            return regs[RxdByte / 4];
        }

        private ISPIPeripheral SpiPart()
        {
            var lacks = (Wrong(0x508, true) ? "SCK " : "") + (Wrong(0x50C, true) ? "MOSI " : "") + (Wrong(0x510, false) ? "MISO" : "");
            spiLacks = Lacks(lacks.Trim(), "spi");
            return spiLacks.Contains("SCK") ? null : spi.Part;
        }

        // A byte each way; a line that is not connected floats high for the part and reads 0 for the unit (assumed).
        private byte SpiByte(ISPIPeripheral part, byte b)
        {
            var got = part == null ? (byte)0 : part.Transmit(spiLacks.Contains("MOSI") ? (byte)0xFF : b);
            return spiLacks.Contains("MISO") ? (byte)0 : got;
        }

        private bool Open(long psel)
        {
            return (regs[psel / 4] >> 31) != 0;
        }

        // The pin of this PSEL register is not connected, or its GPIO direction (PIN_CNF bit 0) is not the one demanded.
        private bool Wrong(long psel, bool output)
        {
            var pin = regs[psel / 4] & 0x3F;
            return Open(psel) || ((bus.ReadDoubleWord(PinCnf + 0x300 * (pin >> 5) + 4 * (pin & 31)) & 1) != 0) != output;
        }

        // Gives back what counts as missing (nothing when lenient); one line in the log when that changes.
        private string Lacks(string what, string kind)
        {
            if(!Strict)
            {
                return "";
            }
            if(what != said)
            {
                said = what;
                if(what != "")
                {
                    var name = machine.GetLocalName(this);
                    this.Log(LogLevel.Warning, "chip setup: {0}{1} lacks {2}", kind, name.Substring(name.Length - 1), what);
                }
            }
            return what;
        }

        private double SpiHz()
        {
            switch(regs[Frequency / 4])
            {
            case 0x02000000: return 125e3;
            case 0x04000000: return 250e3;
            case 0x08000000: return 500e3;
            case 0x10000000: return 1e6;
            case 0x20000000: return 2e6;
            case 0x40000000: return 4e6;
            case 0x80000000: return 8e6;
            case 0x0A000000: case 0x14000000:
                if(fast)
                {
                    return regs[Frequency / 4] == 0x0A000000 ? 16e6 : 32e6;
                }
                this.Log(LogLevel.Error, "16 and 32 MHz work on SPIM3 only");
                return 8e6;
            default:
                this.Log(LogLevel.Error, "FREQUENCY 0x{0:X8} is not an SPI frequency", regs[Frequency / 4]);
                return 125e3;
            }
        }

        // ---- common ----

        private void Elapsed()
        {
            timer.Enabled = false;
            if(mode == Spim)
            {
                SpimDone(Math.Max(sent, count));
            }
            else if(mode == Spi)
            {
                SpiByteDone();
            }
            else if(step == Step.Address)
            {
                AddressDone();
            }
            else if(step == Step.Byte)
            {
                ByteDone();
            }
            else if(step == Step.Stopping)
            {
                StopDone();
            }
        }

        private void Wait(long ns)
        {
            timer.Limit = (ulong)Math.Max(1, ns * (TicksPerSecond / 1000000) / 1000);
            timer.ResetValue();
            timer.Enabled = true;
        }

        private void Raise(int bit)
        {
            events |= 1u << bit;
            UpdateIrq();
            EventTriggered?.Invoke((uint)(0x100 + 4 * bit));
        }

        private void UpdateIrq()
        {
            IRQ.Set((events & inten) != 0);
        }

        private bool InRam(uint address, int length)
        {
            if(address >= RamStart && address + (ulong)length <= RamEnd)
            {
                return true;
            }
            this.Log(LogLevel.Error, "EasyDMA buffer 0x{0:X8} ({1} bytes) is not in RAM", address, length);
            return false;
        }

        private void Release()
        {
            step = Step.Idle;
            startNext = Start.None;
            stopNext = suspendNext = refused = false;
            target = null;
            written.Clear();
            txd.Clear();
            if(mode != Twi)                              // the last byte of a TWI read is read after the STOP
            {
                rxd.Clear();
            }
        }

        private long BitNs
        {
            get
            {
                switch(regs[Frequency / 4])
                {
                case 0x01980000: return 10000;
                case 0x04000000: return 4000;
                case 0x06400000: case 0x06680000: return 2500;       // TWIM's and TWI's value for 400 kHz
                default:
                    this.Log(LogLevel.Error, "FREQUENCY 0x{0:X8} is not a TWI frequency", regs[Frequency / 4]);
                    return 10000;
                }
            }
        }

        private enum Step { Idle, Address, Byte, Held, Suspended, Stopping, Blocked, Halted }
        private enum Start { None, Tx, Rx }

        private const uint Off = 0, Spi = 1, Twi = 5, Twim = 6, Spim = 7;
        private const long Shorts = 0x200, ErrorSrc = 0x4C4, Enable = 0x500, RxdByte = 0x518, TxdByte = 0x51C, Frequency = 0x524;
        private const long RxPtr = 0x534, RxMax = 0x538, RxAmount = 0x53C, RxList = 0x540;
        private const long TxPtr = 0x544, TxMax = 0x548, TxAmount = 0x54C, TxList = 0x550, Address = 0x588, Orc = 0x5C0;
        private const ulong PinCnf = 0x50000700;                 // P0; P1 is 0x300 further
        private const uint RamStart = 0x20000000, RamEnd = 0x20040000;
        private const long TicksPerSecond = 16000000;

        private readonly IMachine machine;
        private readonly IBusController bus;
        private string said = "", spiLacks = "";
        private readonly SPI.SimoraNrfSpiBus spi;
        private readonly bool twi, fast;
        private readonly LimitTimer timer;
        private readonly uint[] regs = new uint[0x400];
        private readonly List<byte> written = new List<byte>();
        private readonly Queue<byte> txd = new Queue<byte>();
        private readonly Queue<byte> rxd = new Queue<byte>();
        private uint events, inten, mode, pointer;
        private Step step;
        private Start startNext;
        private bool stopNext, suspendNext, refused, reading, dmaOk;
        private int index, count, sent, moved;            // moved: the part's bytes since its address
        private byte[] incoming, answer;
        private II2CPeripheral target;
    }
}
