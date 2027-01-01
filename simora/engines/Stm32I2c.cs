// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the STM32 I2C master of the F1/F4/L1 family (RM0383 chapter 18, RM0008 chapter 26) for Renode, in place
// of Renode's STM32F1_I2C. Loaded with `include @Stm32I2c.cs`; renode.py puts it in the platform description:
//   i2c1: I2C.SimoraStm32I2c @ sysbus 0x40005400
//       EventInterrupt -> nvic@31
//       ErrorInterrupt -> nvic@32
// Why: Renode's model serves a multi-byte read from one slave Read (the bridge had to read ahead 32 bytes) and has
// no way for a device to refuse a read. This one receives byte by byte as the chip does (DR plus the shift register,
// ACK and POS decide which byte is the last one) and asks a child that has `AcceptsRead()` / `AcceptsWrite()` (SimoraSocketI2C)
// whether it acknowledges a read address: a sensor still measuring (SHT4x) NACKs, and the firmware sees AF.
// Reception is lazy: a byte arrives when the firmware next reads SR1 or DR and there is room, so the order of
// ACK/POS/STOP writes the reference manual asks for (and the HAL follows) decides the byte count, as on the chip.
// Time: see Took(). Not modelled: TRISE, arbitration, 10-bit addresses, the slave mode, SMBus, PEC.
using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.Structure;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.I2C
{
    public class SimoraStm32I2c : SimpleContainer<II2CPeripheral>, IBytePeripheral, IWordPeripheral, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32I2c(IMachine machine) : base(machine)
        {
            EventInterrupt = new GPIO();
            ErrorInterrupt = new GPIO();
            refusal = new LimitTimer(machine.ClockSource, 1000000, this, "simora-i2c-nack", 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            refusal.LimitReached += () => { if(arriving) { Arrived(); } else { Refused(); } };
            Reset();
        }

        public long Size { get { return 0x400; } }
        public GPIO EventInterrupt { get; private set; }
        public GPIO ErrorInterrupt { get; private set; }
        private bool sr1Read;                             // since ADDR came
        public Func<bool> BusHeld { get; set; }           // I2cHold.cs: a part holds SDA low

        public Func<int, int, int, int> Room { get; set; }   // I2cHold.cs: of the next bytes of a part, how many move before it holds SCL

        // The DMA moves bytes (PSIZE = 8 bit)
        public byte ReadByte(long offset) => (byte)(offset % 4 == 0 ? ReadDoubleWord(offset) : 0);

        public void WriteByte(long offset, byte value)
        {
            if(offset == 0x10) { WriteDoubleWord(offset, value); }
        }

        public ushort ReadWord(long offset) => (ushort)(offset % 4 == 0 ? ReadDoubleWord(offset) : 0);

        public void WriteWord(long offset, ushort value)
        {
            if(offset == 0x10) { WriteDoubleWord(offset, value); }
        }

        public uint ReadDoubleWord(long offset)
        {
            uint value;
            switch(offset)
            {
            case 0x00: value = cr1; break;
            case 0x04: value = cr2; break;
            case 0x08: value = oar1; break;
            case 0x0C: value = oar2; break;
            case 0x10: value = ReadData(); break;
            case 0x14:
                Pump();
                value = Sr1();
                if(fresh) { value &= ~(1u << 2); }        // BTF comes a byte's time after TXE: a handler that asks at once sees TXE alone
                fresh = false;
                sr1Read = addr;
                break;
            case 0x18:
                value = Sr2();
                if(addr && sr1Read)                       // ADDR: cleared by reading SR1 then SR2; HAL's interrupt handler reads SR2 first, which clears nothing
                {
                    addr = false;
                    addressed = true;
                }
                break;
            case 0x1C: value = ccr; break;
            case 0x20: value = trise; break;
            case 0x24: value = fltr; break;
            default: value = 0; break;
            }
            UpdateIrq();
            return value;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x00: WriteCr1(value & 0xFFFF); break;
            case 0x04: cr2 = value & 0x1F3F; break;
            case 0x08: oar1 = value & 0xC3FF; break;
            case 0x0C: oar2 = value & 0xFF; break;
            case 0x10: WriteData((byte)value); break;
            case 0x14: errors &= value & 0xDF00; break;   // the error flags are rc_w0
            case 0x1C: ccr = value & 0xCFFF; break;
            case 0x20: trise = value & 0x3F; break;
            case 0x24: fltr = value & 0x1F; break;
            }
            UpdateIrq();
        }

        public override void Reset()
        {
            cr1 = cr2 = oar1 = oar2 = ccr = fltr = 0;
            trise = 2;
            errors = 0;
            stuck = false;
            ResetTransfer();
            UpdateIrq();
        }

        private void WriteCr1(uint value)
        {
            if((value & Swrst) != 0)
            {
                Reset();
                cr1 = Swrst;
                return;
            }
            var start = (value & Start) != 0;
            var stop = (value & Stop) != 0;
            cr1 = value & ~(Start | Stop);
            if((cr1 & Pe) == 0)
            {
                stuck = false;
                Finish();                                 // PE off: the peripheral lets go of the bus
                return;
            }
            if(start)
            {
                GenerateStart();
            }
            else if(stop)
            {
                stopPending = true;
                cr1 |= Stop;                              // reads back set until the STOP is on the bus
                Pump();
            }
        }

        // I2cHold.cs: SDA rose while SCL was high, which is a STOP.
        public void StopSeen()
        {
            stuck = false;
            if(!master || target == null) { return; }
            foreach(var b in halted) { Send(b); }         // the part let SCL go: what waited goes out
            halted.Clear();
            Pump();
            UpdateIrq();
        }

        private bool Halted() { return target != null && Room != null && Room(slave, moved, 1) == 0; }

        private void Send(byte value)
        {
            pending.Add(value);
            moved++;
            written = true;                               // the byte left the shift register: BTF, TXE
            Took(9);
            if(Refuses(target, pending))
            {
                nacked = true;                            // neither TXE nor BTF after this
                errors |= Af;
            }
        }

        // BUSY rises with SDA low and falls with a STOP, which a held bus does not get, or with PE off.
        private bool Stuck()
        {
            stuck |= !master && (cr1 & Pe) != 0 && BusHeld != null && BusHeld();
            return stuck;
        }

        // An address nobody takes: START and nine clocks later AF is set (100 us in standard mode, 25 us in fast mode). Without that time a loop
        // that asks an EEPROM until it has written (HAL_I2C_IsDeviceReady) ran out of its trials in the first microseconds of the 5 ms.
        private void Refuse()
        {
            refusal.Limit = Owed((ccr & 1u << 15) != 0 ? 25 : 100);
            refusal.ResetValue();
            refusal.Enabled = true;
        }

        private void Refused()
        {
            refusal.Enabled = false;
            errors |= Af;
            UpdateIrq();
        }

        public bool DmaAsks(bool toPeripheral, long offset)
        {
            if(offset != 0x10 || (cr2 & DmaEn) == 0)
            {
                return false;
            }
            Pump();
            return (Sr1() & (toPeripheral ? 1u << 7 : 1u << 6)) != 0;
        }

        public void DmaLast()
        {
            last |= reading && (cr2 & Last) != 0;         // the byte in DR is the last one: NACKed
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

        private void GenerateStart()
        {
            if(Stuck())
            {
                cr1 |= Start;                             // the unit waits for a free bus: no SB
                return;
            }
            Flush();                                      // a repeated START ends the write before it
            stopPending = false;
            refusal.Enabled = false;
            arriving = nacked = false;
            sb = true;
            master = true;
            addressed = false;
            addr = false;
            reading = false;
            target = null;
            dr = null;
            shift = null;
            last = false;
            posNack = false;
            written = false;
        }

        private void WriteData(byte value)
        {
            if(sb)                                        // the address byte (SB: read SR1, then write DR)
            {
                sb = false;
                reading = (value & 1) != 0;
                var address = value >> 1;
                if(!TryGetByAddress(address, out target))
                {
                    target = null;
                    Nobody(address);
                    Refuse();
                    return;
                }
                if(reading && !AcceptsRead(target))
                {
                    this.Log(LogLevel.Debug, "0x{0:X2} refused the read address", address);
                    Refuse();
                    return;
                }
                if(!reading && !Accepts(target, "AcceptsWrite"))   // a part behind a closed multiplexer channel
                {
                    this.Log(LogLevel.Debug, "0x{0:X2} refused the write address", address);
                    Refuse();
                    return;
                }
                slave = address;
                Address();
                return;
            }
            if(master && addressed && !reading && target != null)
            {
                fresh = true;
                if(halted.Count > 0 || Halted())
                {
                    halted.Add(value);                    // one in the shift register, one in DR
                    return;
                }
                Send(value);
            }
        }

        private void Arrived()
        {
            refusal.Enabled = false;
            arriving = false;
            addr = true;
            sr1Read = false;
            moved = 0;
            if(Room != null) { Room(slave, 0, 0); }
            UpdateIrq();
        }

        // The bus's time. Bytes reach the part at once, and the time that they take (nine clocks each) is owed: the next address comes after it, so a
        // loop of transfers lasts as long as on the chip, and one transfer ends early by its data. No clock rate known: no time at all.
        private double Now()
        {
            if(machine.SystemBus.TryGetCurrentCPU(out var current) && current is Antmicro.Renode.Peripherals.CPU.TranslationCPU cpu)
            {
                cpu.SyncTime();                           // else the start of the CPU's quantum
            }
            return machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private void Took(int clocks)
        {
            if(clockUs > 0) { busyUntil = Math.Max(busyUntil, Now()) + clocks * clockUs; }
        }

        private ulong Owed(double more)
        {
            return clockUs > 0 ? (ulong)Math.Ceiling(Math.Max(0, busyUntil - Now()) + more) : (ulong)Math.Ceiling(more);
        }

        private void Address()                            // START, address and its acknowledge: ten clocks
        {
            var method = target.GetType().GetMethod("BusHz", Type.EmptyTypes);
            var hz = method == null ? 0 : (ulong)method.Invoke(target, null);
            clockUs = hz == 0 ? 0 : 1e6 / hz;
            if(clockUs == 0)
            {
                Arrived();
                return;
            }
            arriving = true;
            refusal.Limit = Owed(10 * clockUs);
            refusal.ResetValue();
            refusal.Enabled = true;
        }

        private static bool Refuses(II2CPeripheral device, List<byte> sent)
        {
            var method = device.GetType().GetMethod("Refuses", new[] { typeof(List<byte>) });
            return method != null && (bool)method.Invoke(device, new object[] { sent });
        }

        private uint ReadData()
        {
            Pump();
            uint value = dr ?? 0;
            dr = null;
            Pump();
            return value;
        }

        // Move bytes the way the receiver does: shift register to DR when DR is free, a new byte into the shift
        // register while the transfer goes on. A byte received with ACK clear (or, with POS, after ACK was clear at
        // the byte before) is NACKed and is the last one; a STOP set while the receiver waits for room ends it too.
        private void Pump()
        {
            if(dr == null && shift != null)               // after the STOP too: the last bytes stay readable
            {
                dr = shift;
                shift = null;
            }
            if(master && addressed && reading && target != null)
            {
                while(true)
                {
                    if(dr == null && shift != null)
                    {
                        dr = shift;
                        shift = null;
                        continue;
                    }
                    if(shift == null && !last && !((cr2 & DmaEn) != 0 && dr != null) &&   // with DMA nothing is read ahead: EOT tells the end
                        !(stopPending && dr != null) && !Halted())
                    {
                        moved++;
                        Took(9);
                        var bytes = target.Read(1);
                        shift = bytes.Length > 0 ? bytes[0] : (byte)0xFF;
                        var ack = (cr1 & Ack) != 0;
                        bool nack;
                        if((cr1 & Pos) != 0)
                        {
                            nack = posNack;
                            posNack = !ack;
                        }
                        else
                        {
                            nack = !ack;
                        }
                        last = nack || stopPending;
                        continue;
                    }
                    break;
                }
            }
            if(stopPending && (!reading || !addressed || target == null || last || shift != null) && !(addressed && Halted()))
            {
                Flush();
                if(target != null)
                {
                    target.FinishTransmission();
                    Took(1);
                }
                var keep = dr;
                var keepShift = shift;
                ResetTransfer();
                dr = keep;                                // bytes already received stay readable after STOP
                shift = keepShift;
                if(dr == null && shift != null)
                {
                    dr = shift;
                    shift = null;
                }
            }
        }

        private static bool AcceptsRead(II2CPeripheral device)
        {
            return Accepts(device, "AcceptsRead");
        }

        private static bool Accepts(II2CPeripheral device, string name)
        {
            var method = device.GetType().GetMethod(name, Type.EmptyTypes);
            return method == null || (bool)method.Invoke(device, null);
        }

        private uint Sr1()
        {
            uint s = errors;
            if(sb) s |= 1u << 0;
            if(addr) s |= 1u << 1;
            if(master && addressed && target != null)
            {
                if(reading)
                {
                    if(dr != null && shift != null) s |= 1u << 2;   // BTF
                }
                else if(!nacked)
                {
                    if(halted.Count < 2) s |= 1u << 7;               // TXE: the data register is full only while the part holds SCL
                    if(written && halted.Count == 0) s |= 1u << 2;   // BTF
                }
            }
            if(dr != null) s |= 1u << 6;                             // RXNE
            return s;
        }

        private uint Sr2()
        {
            uint s = 0;
            if(master) s |= 1u << 0 | 1u << 1;                       // MSL, BUSY
            else if(Stuck()) s |= 1u << 1;
            if(master && target != null && !reading && (addr || addressed)) s |= 1u << 2;   // TRA
            return s;
        }

        private void Flush()
        {
            if(target != null && !reading && pending.Count > 0)
            {
                target.Write(pending.ToArray());
            }
            pending.Clear();
        }

        private void Finish()
        {
            Flush();
            if(target != null && master)
            {
                target.FinishTransmission();
            }
            ResetTransfer();
        }

        private void ResetTransfer()
        {
            refusal.Enabled = false;
            pending.Clear();
            halted.Clear();
            target = null;
            arriving = nacked = master = sb = addr = addressed = reading = last = posNack = written = stopPending = false;
            dr = null;
            shift = null;
            cr1 &= ~(Start | Stop);
        }

        private void UpdateIrq()
        {
            var s = Sr1();
            if(master && addressed && reading && target != null && dr == null && !last && !Halted())
            {
                s |= 1u << 6;                                        // a byte is on its way: the handler's read of SR1 brings it
            }
            var evt = (cr2 & ItEvtEn) != 0 && ((s & 0x1F) != 0 || ((cr2 & ItBufEn) != 0 && (s & 0xC0) != 0));
            var err = (cr2 & ItErrEn) != 0 && (errors & 0xDF00) != 0;
            EventInterrupt.Set(evt);
            ErrorInterrupt.Set(err);
        }

        private const uint Pe = 1u << 0, Start = 1u << 8, Stop = 1u << 9, Ack = 1u << 10, Pos = 1u << 11, Swrst = 1u << 15;
        private const uint ItErrEn = 1u << 8, ItEvtEn = 1u << 9, ItBufEn = 1u << 10;
        private const uint Af = 1u << 10, DmaEn = 1u << 11, Last = 1u << 12;
        private readonly LimitTimer refusal;

        private uint cr1, cr2, oar1, oar2, ccr, trise, fltr, errors;
        private double clockUs, busyUntil;                // a clock of SCL in us; the bus is still busy until then (us of virtual time)
        private bool arriving, nacked, fresh, stuck, master, sb, addr, addressed, reading, last, posNack, written, stopPending;
        private byte? dr, shift;
        private int slave, moved;                         // the part's address, its bytes in this transfer
        private readonly List<byte> halted = new List<byte>();
        private II2CPeripheral target;
        private readonly List<byte> pending = new List<byte>();
    }
}
