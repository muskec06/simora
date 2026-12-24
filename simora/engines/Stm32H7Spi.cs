// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the SPI of the STM32H7 (RM0433 chapter 50) as a master for Renode, whose STM32H7 platform has SPI4 only (the others are tags).
// renode.py puts it in the platform copy:
//   spi1: SPI.SimoraStm32H7Spi @ sysbus 0x40013000
//       IRQ -> nvic@35
// A transfer: the firmware writes TSIZE while the unit is off, sets SPE, then CSTART; frames move from the transmit FIFO to the receive FIFO
// while both have room, and after TSIZE frames EOT is set and CSTART clears. TSIZE 0 goes on until CSUSP. Frames of 4 to 32 bits: a device
// gets whole bytes, the high byte of a frame first. CFG1, CFG2 and TSIZE keep their value while SPE is set, as on the chip (a warning says so).
// With SSM the unit needs SSI high (or SSOE), else MODF switches it off.
// Not modelled: time (a frame takes none, so the receiver holds the clock instead of an overrun: OVR never comes), LSBFRST, CRC, TI mode, the
// slave mode, I2S, the NSS output, MSSI and MIDI delays.
using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.Structure;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.SPI
{
    public class SimoraStm32H7Spi : NullRegistrationPointPeripheralContainer<ISPIPeripheral>, IDoubleWordPeripheral, IWordPeripheral, IBytePeripheral, IKnownSize
    {
        public SimoraStm32H7Spi(IMachine machine, int fifo = 16) : base(machine)
        {
            fifoBytes = fifo;   // SPI1 to SPI3: 16 bytes, SPI4 to SPI6: 8
            IRQ = new GPIO();
            Reset();
        }

        public long Size => 0x400;
        public GPIO IRQ { get; }

        public override void Reset()
        {
            cr1 = cr2 = cfg2 = ier = flags = 0;
            cfg1 = 0x00070007;
            tx.Clear();
            rx.Clear();
            written = done = 0;
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return cr1;
            case 0x04: return cr2;
            case 0x08: return cfg1;
            case 0x0C: return cfg2;
            case 0x10: return ier;
            case 0x14: return Status();
            case 0x30: return Pop(4);
            default: return 0;
            }
        }

        public ushort ReadWord(long offset) => (offset & ~3) == 0x30 ? (ushort)Pop(2) : (ushort)(ReadDoubleWord(offset & ~3) >> (int)(8 * (offset & 2)));

        public byte ReadByte(long offset) => (offset & ~3) == 0x30 ? (byte)Pop(1) : (byte)(ReadDoubleWord(offset & ~3) >> (int)(8 * (offset & 3)));

        public void WriteWord(long offset, ushort value)
        {
            if((offset & ~3) == 0x20) { Push(value, 2); return; }
            var sh = (int)(8 * (offset & 2));
            WriteDoubleWord(offset & ~3, ReadDoubleWord(offset & ~3) & ~(0xFFFFu << sh) | (uint)value << sh);
        }

        public void WriteByte(long offset, byte value)
        {
            if((offset & ~3) == 0x20) { Push(value, 1); return; }
            var sh = (int)(8 * (offset & 3));
            WriteDoubleWord(offset & ~3, ReadDoubleWord(offset & ~3) & ~(0xFFu << sh) | (uint)value << sh);
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var on = (cr1 & Spe) != 0;
            switch(offset)
            {
            case 0x00:
                Control(value);
                break;
            case 0x04:
                if(Closed(on, "CR2", cr2, value)) { cr2 = value; }
                break;
            case 0x08:
                if(Closed(on, "CFG1", cfg1, value)) { cfg1 = value; }
                break;
            case 0x0C:
                if(Closed(on, "CFG2", cfg2, value)) { cfg2 = value; }
                break;
            case 0x10:
                ier = value;
                break;
            case 0x18:
                flags &= ~(value & 0xFF8);
                break;
            case 0x20:
                Push(value, 4);
                break;
            }
            Update();
        }

        private bool Closed(bool on, string name, uint old, uint value)
        {
            if(on && old != value)
            {
                this.Log(LogLevel.Warning, "{0} written while SPE is set: the chip ignores it", name);
            }
            return !on;
        }

        private void Control(uint value)
        {
            var was = cr1;
            cr1 = value & (Spe | Ssi | 0xF901u) | (was & Cstart);
            if((cr1 & Spe) == 0)
            {
                if((was & Spe) != 0)   // off: both FIFOs are emptied, the transfer ends
                {
                    tx.Clear();
                    rx.Clear();
                    written = done = 0;
                    RegisteredPeripheral?.FinishTransmission();
                }
                cr1 &= ~Cstart;
                return;
            }
            if((cfg2 & Master) == 0 || ((cfg2 & Ssm) != 0 && (cr1 & Ssi) == 0 && (cfg2 & Ssoe) == 0))
            {
                if((cfg2 & Master) != 0)
                {
                    flags |= Modf;   // software NSS held low: another master has the bus
                }
                cr1 &= ~(Spe | Cstart);
                cfg2 &= ~Master;
                this.Log(LogLevel.Warning, "SPE without the master mode (MASTER, and SSI high with SSM): nothing is sent");
                return;
            }
            if((value & Cstart) != 0)
            {
                cr1 |= Cstart;
            }
            if((value & Csusp) != 0 && (cr1 & Cstart) != 0)
            {
                cr1 &= ~Cstart;
                flags |= Susp;
            }
            Run();
        }

        private void Push(uint value, int bytes)
        {
            if((cr1 & Spe) == 0)
            {
                this.Log(LogLevel.Warning, "TXDR written while SPE is clear: lost");
                return;
            }
            for(var at = 0; at < bytes; at += FrameBytes)   // packed frames, the first in the low bits
            {
                if((Tsize != 0 && written >= Tsize) || (tx.Count + 1) * FrameBytes > fifoBytes)
                {
                    this.Log(LogLevel.Warning, "TXDR written without TXP: lost");
                    break;
                }
                tx.Enqueue(FrameBytes == 4 ? value : value >> (8 * at) & ((1u << (8 * FrameBytes)) - 1));
                written++;
            }
            Run();
            Update();
        }

        private uint Pop(int bytes)
        {
            uint v = 0;
            for(var at = 0; at < bytes && rx.Count > 0; at += FrameBytes)
            {
                v |= rx.Dequeue() << (8 * at);
            }
            Run();
            Update();
            return v;
        }

        private void Run()
        {
            var comm = cfg2 >> 17 & 3;   // 0 both ways, 1 transmit only, 2 receive only
            while((cr1 & (Spe | Cstart)) == (Spe | Cstart) && (Tsize == 0 || done < Tsize))
            {
                if((comm != 2 && tx.Count == 0) || (comm != 1 && (rx.Count + 1) * FrameBytes > fifoBytes))
                {
                    break;
                }
                var frame = comm == 2 ? 0xFFFFFFFFu : tx.Dequeue();
                uint back = 0;
                for(var i = FrameBytes - 1; i >= 0; --i)
                {
                    back |= (uint)(RegisteredPeripheral?.Transmit((byte)(frame >> (8 * i))) ?? 0xFF) << (8 * i);
                }
                if(comm != 1)
                {
                    rx.Enqueue(back);
                }
                done++;
                if(Tsize != 0 && done == Tsize)
                {
                    flags |= Eot | Txtf;
                    cr1 &= ~Cstart;
                }
            }
        }

        private uint Status()
        {
            var threshold = (int)(cfg1 >> 5 & 0xF) + 1;
            var v = flags;
            if(rx.Count >= threshold) { v |= Rxp; }
            if(TxRoom(threshold)) { v |= Txp; }
            if((v & (Rxp | Txp)) == (Rxp | Txp)) { v |= Dxp; }
            if(tx.Count == 0 && ((cr1 & Cstart) == 0 || Tsize == 0)) { v |= Txc; }
            v |= (uint)(rx.Count * FrameBytes & 3) << 13;                        // RXPLVL
            if(rx.Count * FrameBytes >= 4) { v |= 1u << 15; }                      // RXWNE
            return v | (Tsize == 0 ? 0 : (Tsize - done) << 16);
        }

        private bool TxRoom(int threshold)
        {
            return (cr1 & Spe) != 0 && (Tsize == 0 || written < Tsize) && (tx.Count + threshold) * FrameBytes <= fifoBytes;
        }

        private void Update()
        {
            IRQ.Set((Status() & ier & 0x7FF) != 0);
        }

        private uint Tsize => cr2 & 0xFFFF;
        private int FrameBytes => (cfg1 & 0x1F) < 8 ? 1 : (cfg1 & 0x1F) < 16 ? 2 : 4;

        private readonly int fifoBytes;
        private readonly Queue<uint> tx = new Queue<uint>(), rx = new Queue<uint>();
        private uint cr1, cr2, cfg1, cfg2, ier, flags, written, done;

        private const uint Spe = 1u << 0, Cstart = 1u << 9, Csusp = 1u << 10, Ssi = 1u << 12;
        private const uint Master = 1u << 22, Ssm = 1u << 26, Ssoe = 1u << 29;
        private const uint Rxp = 1u << 0, Txp = 1u << 1, Dxp = 1u << 2, Eot = 1u << 3, Txtf = 1u << 4, Modf = 1u << 9, Susp = 1u << 11, Txc = 1u << 12;
    }
}
