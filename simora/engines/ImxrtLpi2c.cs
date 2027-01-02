// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT LPI2C master for Renode 1.17, which has no LPI2C model. Loaded with `include @ImxrtLpi2c.cs`
// and placed by renode.py in a platform description:
//   lpi2c1: I2C.SimoraImxrtLpi2c @ sysbus 0x403F0000
//       IRQ -> nvic@28
// Children (I2C.SimoraSocketI2C and others) register on it by 7-bit address: `bme: I2C.SimoraSocketI2C @ lpi2c1 0x76`.
// Master only, command FIFO as the reference manual describes it: MTDR commands 0 transmit, 1 receive (DATA + 1
// bytes), 2 STOP, 3 receive and discard, 4 START with address and R/W bit. Writes are handed to the child when the next START,
// a receive or the STOP arrives (a combined transfer shows up as Write then Read, as on the STM32 controllers);
// the STOP calls FinishTransmission. An address nobody answers, or whose device refuses it now
// (`AcceptsRead()` / `AcceptsWrite()`, SimoraSocketI2C), sets NDF and drops the commands until STOP.
// Not modelled: timing (MCCR, prescaler: every transaction takes no virtual time), clock stretching, arbitration,
// 10-bit addresses, high-speed mode, DMA, the slave, MFCR watermarks (TDF is set unless a held bus stops the FIFO, RDF while bytes wait),
// the FIFO depth (4 words on the chip, unlimited here) and the pin timeout.
using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.Structure;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.I2C
{
    public class SimoraImxrtLpi2c : SimpleContainer<II2CPeripheral>, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtLpi2c(IMachine machine) : base(machine)
        {
            IRQ = new GPIO();
        }

        public long Size { get { return 0x4000; } }
        public GPIO IRQ { get; private set; }
        public Func<bool> BusHeld { get; set; }           // I2cHold.cs: a part holds SDA low

        public Func<int, int, int, int> Room { get; set; }   // I2cHold.cs: of the next bytes of a part, how many move before it holds SCL

        // I2cHold.cs: SDA rose while SCL was high, which is a STOP: the commands that waited go out.
        public void StopSeen()
        {
            var words = waiting.ToArray();
            waiting.Clear();
            foreach(var word in words)
            {
                Command(word);
            }
            UpdateIrq();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return 0x01000003;                 // VERID
            case 0x04: return 0x00000022;                 // PARAM: 4-word FIFOs
            case 0x10: return mcr;
            case 0x14: return Status();
            case 0x18: return mier;
            case 0x1C: return mder;
            case 0x20: return mcfgr0;
            case 0x24: return mcfgr1;
            case 0x28: return mcfgr2;
            case 0x2C: return mcfgr3;
            case 0x40: return 0;                          // MDMR
            case 0x48: return mccr0;
            case 0x50: return mccr1;
            case 0x58: return mfcr;
            case 0x5C: return (uint)(rx.Count << 16);     // MFSR: TXCOUNT 0, RXCOUNT
            case 0x70:                                    // MRDR
                if(rx.Count == 0)
                {
                    return 1u << 14;                      // RXEMPTY
                }
                return rx.Dequeue();
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x10:
                if((value & 2) != 0)                      // RST
                {
                    Reset();
                    return;
                }
                mcr = value & 0x0F;
                if((value & 0x200) != 0) rx.Clear();      // RRF
                if((value & 0x100) != 0) waiting.Clear(); // RTF
                break;
            case 0x14:                                    // write 1 to clear
                flags &= ~(value & 0x7F00);
                break;
            case 0x18: mier = value; break;
            case 0x1C: mder = value; break;
            case 0x20: mcfgr0 = value; break;
            case 0x24: mcfgr1 = value; break;
            case 0x28: mcfgr2 = value; break;
            case 0x2C: mcfgr3 = value; break;
            case 0x48: mccr0 = value; break;
            case 0x50: mccr1 = value; break;
            case 0x58: mfcr = value; break;
            case 0x60: Command(value); break;
            }
            UpdateIrq();
        }

        public override void Reset()
        {
            mcr = mier = mder = mcfgr0 = mcfgr1 = mcfgr2 = mcfgr3 = mccr0 = mccr1 = mfcr = 0;
            flags = 0;
            rx.Clear();
            ResetTransfer();
            UpdateIrq();
        }

        private uint Status()
        {
            uint s = flags;
            if((mcr & 1) != 0 && waiting.Count == 0)
            {
                s |= 1;                                   // TDF: the command FIFO never fills, but on a held bus nothing leaves it
            }
            if(rx.Count > 0)
            {
                s |= 2;                                   // RDF
            }
            if(busy)
            {
                s |= (1u << 24) | (1u << 25);             // MBF, BBF
            }
            else if(BusHeld != null && BusHeld())
            {
                s |= 1u << 25;                            // BBF alone
            }
            return s;
        }

        private void Command(uint value)
        {
            if((mcr & 1) == 0)
            {
                return;                                   // MEN off: the FIFO is not accepting
            }
            if(waiting.Count > 0 || (!busy && BusHeld != null && BusHeld()))
            {
                waiting.Add(value);                       // a START waits for a free bus, and what follows it for the START
                return;
            }
            var data = (byte)(value & 0xFF);
            var cmd = (value >> 8) & 7;
            if(busy && target != null && Room != null && (cmd == 0 || cmd == 1 || cmd == 2))
            {
                var want = cmd == 1 ? data + 1 : 1;
                var free = Room(slave, moved, want);
                if(free < want)                           // the part holds SCL: the rest waits
                {
                    if(free > 0) { Command(1u << 8 | (uint)(free - 1)); }
                    Command2(cmd << 8 | (cmd == 1 ? (uint)(want - free - 1) : data));
                    return;
                }
                if(cmd != 2) { moved += want; }
            }
            if(dead && cmd != 2 && cmd != 4 && cmd != 5)
            {
                return;                                   // after a NACK only STOP (or a new START) is taken
            }
            switch(cmd)
            {
            case 0:                                       // TXD
                if(target != null && !reading)
                {
                    pending.Add(data);
                    if(Refuses(target, pending))
                    {
                        flags |= 1u << 10;                // NDF: only the STOP is taken now
                        dead = true;
                    }
                }
                break;
            case 1:                                       // RXD: DATA + 1 bytes
                if(target != null && reading)
                {
                    var bytes = target.Read(data + 1);
                    for(var i = 0; i < data + 1; i++)
                    {
                        rx.Enqueue(i < bytes.Length ? bytes[i] : (byte)0xFF);
                    }
                }
                break;
            case 3:                                       // the same, but the bytes are dropped
                if(target != null && reading)
                {
                    target.Read(data + 1);
                }
                break;
            case 2:                                       // STOP
                Flush();
                if(target != null)
                {
                    target.FinishTransmission();
                }
                ResetTransfer();
                flags |= 1u << 9;                         // SDF
                break;
            case 4:
            case 5:                                       // START (5: a NACK is not an error)
                Flush();
                dead = false;
                busy = true;
                var address = data >> 1;
                reading = (data & 1) != 0;
                var there = TryGetByAddress(address, out target);
                if(!there)
                {
                    Nobody(address);
                }
                if(!there || !Accepts(target, reading ? "AcceptsRead" : "AcceptsWrite"))
                {
                    target = null;
                    flags |= 1u << 10;                    // NDF
                    dead = true;
                }
                slave = address;
                moved = 0;
                if(target != null && Room != null) { Room(slave, 0, 0); }
                flags |= 1u << 8;                         // EPF
                break;
            default:
                break;
            }
        }

        private void Command2(uint value)                 // after the bytes that still moved
        {
            if(Room(slave, moved, 1) == 0) { waiting.Add(value); } else { Command(value); }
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
        private int slave, moved;                         // the part's address, its bytes since then

        private void Flush()
        {
            if(target != null && pending.Count > 0)
            {
                target.Write(pending.ToArray());
            }
            pending.Clear();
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

        private void ResetTransfer()
        {
            pending.Clear();
            waiting.Clear();
            target = null;
            reading = false;
            busy = false;
            dead = false;
        }

        private void UpdateIrq()
        {
            var on = ((mier & 1) != 0 && (mcr & 1) != 0) || ((mier & 2) != 0 && rx.Count > 0) || ((mier & flags & 0x7F00) != 0);
            IRQ.Set(on);
        }

        private uint mcr, mier, mder, mcfgr0, mcfgr1, mcfgr2, mcfgr3, mccr0, mccr1, mfcr, flags;
        private bool busy, reading, dead;
        private II2CPeripheral target;
        private readonly List<byte> pending = new List<byte>();
        private readonly List<uint> waiting = new List<uint>();
        private readonly Queue<byte> rx = new Queue<byte>();
    }
}
