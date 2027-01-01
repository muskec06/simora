// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the STM32 I2C v2 master (F0/F3/F7/G0/L4..., RM0444 chapter 32, RM0351 chapter 39) for Renode, in place of
// Renode's STM32F7_I2C. Loaded with `include @Stm32I2cV2.cs`; renode.py and stm32gen.py put it in the platform:
//   i2c1: I2C.SimoraStm32I2cV2 @ sysbus 0x40005400
//       EventInterrupt -> nvic@23
// Why: Renode's model (a sealed class) acknowledges every address that has a device, so an EEPROM busy with its
// write cycle, a sensor still measuring and a part behind a closed multiplexer channel all answered. This one asks a
// child that has `AcceptsRead()` / `AcceptsWrite()` (SimoraSocketI2C) at the address phase; a refusal sets NACKF
// and, since the master sends a STOP by itself then, STOPF 3 us later (ST's HAL takes both at once for success).
// NBYTES bytes are asked from the device at once (the master fixes the count, so the device sees the same reads);
// written bytes go to the device as one write at a STOP or a repeated START, RELOAD blocks joined.
// Time: see Took(). Not modelled: arbitration, 10-bit addresses, the slave mode, SMBus, PEC. STOPF or
// TC of a read comes after the firmware took the last byte, on the chip when that byte arrived.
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
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord)]
    public class SimoraStm32I2cV2 : SimpleContainer<II2CPeripheral>, IBytePeripheral, IWordPeripheral, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32I2cV2(IMachine machine) : base(machine)
        {
            EventInterrupt = new GPIO();
            ErrorInterrupt = new GPIO();
            refusal = new LimitTimer(machine.ClockSource, 1000000, this, "simora-i2c-nack", RefusalUs, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            refusal.LimitReached += () => { if(arriving) { Arrived(); } else { Refused(); } };
            Reset();
        }

        public long Size { get { return 0x400; } }
        public GPIO EventInterrupt { get; private set; }
        public GPIO ErrorInterrupt { get; private set; }
        public Func<bool> BusHeld { get; set; }          // I2cHold.cs: a part holds SDA or SCL low
        public Func<bool> ClockHeld { get; set; }        // it is SCL: a START waits as well, but BUSY needs SDA to fall while SCL is high

        // The DMA moves bytes (PSIZE = 8 bit)
        public byte ReadByte(long offset) => (byte)(offset % 4 == 0 ? ReadDoubleWord(offset) : 0);

        public void WriteByte(long offset, byte value)
        {
            if(offset == 0x28) { WriteDoubleWord(offset, value); }
        }

        public ushort ReadWord(long offset) => (ushort)(offset % 4 == 0 ? ReadDoubleWord(offset) : 0);

        public void WriteWord(long offset, ushort value)
        {
            if(offset == 0x28) { WriteDoubleWord(offset, value); }
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return cr1;
            case 0x04: return cr2;
            case 0x08: return oar1;
            case 0x0C: return oar2;
            case 0x10: return timing;
            case 0x14: return timeout;
            case 0x18:
                return Isr();
            case 0x24: return ReadData();
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x00:
                cr1 = value & 0x00FFFFFF;
                if((cr1 & 1) == 0)                       // PE = 0: a software reset of the state and the flags
                {
                    Release();
                    stuck = false;
                    flags = 0;
                    txdr = null;
                }
                break;
            case 0x04: WriteCr2(value); break;
            case 0x08: oar1 = value & 0x87FF; break;
            case 0x0C: oar2 = value & 0x87FE; break;
            case 0x10: timing = value; break;
            case 0x14: timeout = value; break;
            case 0x18:
                if((value & 1) != 0)                     // TXE written 1: flushes the transmit register
                {
                    txdr = null;
                }
                break;
            case 0x1C: flags &= ~(value & (Nackf | Stopf)); break;
            case 0x28:
                txdr = (byte)value;                      // before START too: the HAL preloads the first byte
                Transmit();
                break;
            }
            UpdateIrq();
        }

        public override void Reset()
        {
            cr1 = cr2 = oar1 = oar2 = timing = timeout = flags = 0;
            txdr = null;
            stuck = false;
            Release();
            EventInterrupt.Unset();
            ErrorInterrupt.Unset();
        }

        private void WriteCr2(uint value)
        {
            cr2 = value & ~(Start | Stop | NackBit);     // START, STOP and NACK read 0 once done
            if((cr1 & 1) == 0)
            {
                return;
            }
            if((value & Start) != 0)
            {
                StartTransfer();
            }
            else if((value & Stop) != 0)
            {
                if(busy)
                {
                    Finish();
                }
            }
            else if((flags & Tcr) != 0 && NBytes > 0)    // the next block of a RELOAD transfer
            {
                flags &= ~Tcr;
                BeginBlock();
            }
        }

        public Func<int, int, int, int> Room { get; set; }   // I2cHold.cs: of the next bytes of a part, how many move before it holds SCL

        private int Free(int want) { return target == null || Room == null ? want : Room(slave, moved, want); }

        // I2cHold.cs: SDA rose while SCL was high, which is a STOP; or the part let SCL go, and the transfer goes on.
        public void StopSeen()
        {
            stuck = false;
            if(!busy || !halted) { return; }
            halted = false;
            if(stopHalted) { stopHalted = false; Finish(); }
            else if(reading) { Fetch(); }
            else { Transmit(); }
            UpdateIrq();
        }

        // BUSY rises with SDA low and falls with a STOP, which a held bus does not get, or with PE off.
        private bool Stuck()
        {
            stuck |= !busy && (cr1 & 1) != 0 && BusHeld != null && BusHeld();
            return stuck;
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

        private void StartTransfer()
        {
            if(Stuck())
            {
                cr2 |= Start;                            // the unit waits for a free bus
                return;
            }
            FlushWrite();                                // a repeated START ends the write before it
            flags &= ~(Tc | Tcr);
            received.Clear();
            refusal.Enabled = false;
            arriving = stopAfterNack = false;
            remaining = 0;
            busy = true;
            reading = (cr2 & (1u << 10)) != 0;
            var address = (int)(cr2 >> 1 & 0x7F);
            if(!TryGetByAddress(address, out target))
            {
                target = null;
                Nobody(address);
            }
            else if(!Accepts(target, reading ? "AcceptsRead" : "AcceptsWrite"))
            {
                target = null;
            }
            if(target == null)
            {
                stopAfterNack = false;
                refusal.Limit = Owed(RefusalUs);               // BUSY until the STOP
                refusal.ResetValue();
                refusal.Enabled = true;
                return;
            }
            slave = address;
            Address();
        }

        private void Arrived()
        {
            refusal.Enabled = false;
            arriving = false;
            moved = 0;
            Free(0);
            BeginBlock();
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

        // An address nobody takes: START and nine clocks later NACKF is set. The time is that of fast mode (25 us) whatever TIMINGR says; without any,
        // a loop that asks an EEPROM until it has written (HAL_I2C_IsDeviceReady) ran out of its trials in the first microseconds of the 5 ms.
        private void Refused()
        {
            if(stopAfterNack)
            {
                Release();
                flags |= Stopf;
            }
            else                                         // the master sends the STOP itself, StopUs later: ST's HAL looks at STOPF, NACKF and STOPF in
            {                                            // turn, and took a refused address for a taken one when both came between two looks
                flags |= Nackf;
                stopAfterNack = true;
                refusal.Limit = StopUs;
                refusal.ResetValue();
                refusal.Enabled = true;
            }
            UpdateIrq();
        }

        public bool DmaAsks(bool toPeripheral, long offset)
        {
            return toPeripheral ? offset == 0x28 && (cr1 & 1u << 14) != 0 && Transmitting && txdr == null
                                : offset == 0x24 && (cr1 & 1u << 15) != 0 && received.Count > 0;
        }

        public void DmaLast()
        {
        }

        private void BeginBlock()
        {
            remaining = NBytes;
            if(remaining == 0)
            {
                EndBlock();
            }
            else if(reading)
            {
                fetch = remaining;
                Fetch();
            }
            else
            {
                Transmit();
            }
        }

        private void Fetch()
        {
            while(fetch > 0)
            {
                var n = Free(fetch);
                if(n == 0) { halted = true; return; }
                var data = target.Read(n);
                for(var i = 0; i < n; i++)
                {
                    received.Enqueue(i < data.Length ? data[i] : (byte)0xFF);
                }
                moved += n;
                Took(9 * n);
                fetch -= n;
            }
        }

        private void EndBlock()
        {
            if((cr2 & Reload) != 0)
            {
                flags |= Tcr;
            }
            else if((cr2 & AutoEnd) != 0)
            {
                Finish();
            }
            else
            {
                flags |= Tc;
            }
        }

        private uint ReadData()
        {
            if(received.Count > 0)
            {
                rxdr = received.Dequeue();
                remaining--;
                if(remaining == 0)
                {
                    EndBlock();
                }
                UpdateIrq();
            }
            return rxdr;
        }

        private void Transmit()
        {
            if(!Transmitting || txdr == null)
            {
                return;
            }
            if(Free(1) == 0)
            {
                halted = true;
                return;
            }
            moved++;
            written.Add(txdr.Value);
            txdr = null;
            remaining--;
            Took(9);
            if(Refuses(target, written))
            {
                FlushWrite();
                target.FinishTransmission();
                target = null;
                remaining = 0;
                Refused();                               // NACKF, then the STOP that the master sends itself
                return;
            }
            if(remaining == 0)
            {
                EndBlock();
            }
        }

        private void Finish()                            // STOP on the bus
        {
            if(busy && Free(1) == 0)
            {
                halted = stopHalted = true;
                return;
            }
            FlushWrite();
            if(target != null)
            {
                target.FinishTransmission();
                Took(1);
            }
            flags &= ~(Tc | Tcr);
            flags |= Stopf;
            Release();
        }

        private void FlushWrite()
        {
            if(target != null && written.Count > 0)
            {
                target.Write(written.ToArray());
            }
            written.Clear();
        }

        private void Release()
        {
            busy = halted = stopHalted = arriving = false;
            fetch = 0;
            refusal.Enabled = false;
            stopAfterNack = false;
            target = null;
            remaining = 0;
            written.Clear();
            received.Clear();
        }

        private uint Isr()
        {
            var s = flags;
            if(txdr == null) s |= 1u;                    // TXE
            if(Transmitting && !halted) s |= Txis;
            if(received.Count > 0) s |= Rxne;
            if(busy || Stuck() && !(ClockHeld != null && ClockHeld())) s |= 1u << 15;
            return s;
        }

        private void UpdateIrq()
        {
            var s = Isr();
            // CR1: TXIE 1, RXIE 2, NACKIE 4, STOPIE 5, TCIE 6 (TC and TCR) sit at the bits of their flags
            var on = (s & cr1 & (Txis | Rxne | Nackf | Stopf | Tc)) != 0 || ((s & Tcr) != 0 && (cr1 & Tc) != 0);
            EventInterrupt.Set(on);
        }

        private static bool Accepts(II2CPeripheral device, string name)
        {
            var method = device.GetType().GetMethod(name, Type.EmptyTypes);
            return method == null || (bool)method.Invoke(device, null);
        }

        private bool Transmitting { get { return busy && !reading && target != null && remaining > 0; } }
        private int NBytes { get { return (int)(cr2 >> 16 & 0xFF); } }

        private const ulong RefusalUs = 25, StopUs = 3;   // tLOW and tSU;STO of fast mode, 1.3 and 0.6 us, and an edge
        private readonly LimitTimer refusal;
        private const uint Txis = 1u << 1, Rxne = 1u << 2, Nackf = 1u << 4, Stopf = 1u << 5, Tc = 1u << 6, Tcr = 1u << 7;
        private const uint Start = 1u << 13, Stop = 1u << 14, NackBit = 1u << 15, Reload = 1u << 24, AutoEnd = 1u << 25;

        private uint cr1, cr2, oar1, oar2, timing, timeout, flags;
        private double clockUs, busyUntil;              // a clock of SCL in us; the bus is still busy until then (us of virtual time)
        private bool arriving, stuck, busy, reading, stopAfterNack, halted, stopHalted;     // halted: the part holds SCL
        private int remaining, fetch, slave, moved;     // fetch: bytes to come; moved: the part's bytes since its address
        private byte rxdr;
        private byte? txdr;
        private II2CPeripheral target;
        private readonly List<byte> written = new List<byte>();
        private readonly Queue<byte> received = new Queue<byte>();
    }
}
