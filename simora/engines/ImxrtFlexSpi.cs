// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: FlexSPI2 of the i.MX RT1064 with the chip's own 4 MB flash behind it (RT1064 RM chapter "FlexSPI"), for Renode, whose flash at
// 0x70000000 is plain memory that no command reaches. renode.py loads this file and puts it in the platform copy:
//   flex_spi2: SPI.SimoraImxrtFlexSpi @ sysbus 0x402A4000
//       flashBase: 0x70000000
//
// What it does: registers keep what is written; the look-up table takes writes only after LUTKEY and LUTCR = unlock. IPCMD.TRG runs the
// sequence IPCR1.ISEQID at address IPCR0 with IDATSZ bytes at once: its first instruction must be an SDR command, whose opcode decides:
// 0x06 / 0x04 write enable and disable, 0x05 read status (busy is never seen: each operation is done at once), 0x20 / 0x52 / 0xD8
// erase 4, 32 or 64 KB, 0x02 / 0x32 program within one 256-byte page. As in the flash, an erase or program without a write enable changes
// nothing, and programming only clears bits. INTR gets IPCMDDONE (and IPRXWA with data), or IPCMDERR for a sequence that is not one.
// A command that no model knows is logged. Not modelled: the reads of the AHB side (plain memory), timing, chip select and pads, DMA, FlexSPI1.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.SPI
{
    public class SimoraImxrtFlexSpi : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtFlexSpi(IMachine machine, ulong flashBase = 0x70000000, uint flashSize = 0x400000)
        {
            this.machine = machine;
            this.flashBase = flashBase;
            this.flashSize = flashSize;
            Reset();
        }

        public long Size => 0x4000;

        public void Reset()
        {
            Array.Clear(regs, 0, regs.Length);
            Array.Clear(tx, 0, tx.Length);
            Array.Clear(rx, 0, rx.Length);
            rxBytes = 0;
            unlocked = keyed = writeEnabled = false;
            regs[LutCr / 4] = 1;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset < 0 || offset >= regs.Length * 4)
            {
                return 0;
            }
            switch(offset)
            {
            case Sts0: return 3;                          // SEQIDLE, ARBIDLE
            case IpRxFsts: return (uint)(rxBytes + 7) / 8;   // FILL, in 64-bit steps
            }
            if(offset >= Rfdr && offset < Rfdr + 0x80)
            {
                return BitConverter.ToUInt32(rx, (int)(offset - Rfdr));
            }
            return regs[offset / 4];
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 0 || offset >= regs.Length * 4)
            {
                return;
            }
            if(offset >= Tfdr && offset < Tfdr + 0x80)
            {
                BitConverter.GetBytes(value).CopyTo(tx, (int)(offset - Tfdr));
                return;
            }
            if(offset >= Lut)
            {
                if(unlocked) { regs[offset / 4] = value; }
                return;
            }
            switch(offset)
            {
            case Mcr0: regs[0] = value & ~1u; break;      // SWRESET is done at once
            case Intr: regs[Intr / 4] &= ~value; break;
            case LutKey: keyed = value == 0x5AF05AF0; break;
            case LutCr:
                if(keyed && (value & 3) != 0) { unlocked = (value & 2) != 0; regs[LutCr / 4] = value & 3; }
                keyed = false;
                break;
            case IpCmd: if((value & 1) != 0) { Run(); } break;
            case IpRxFcr: if((value & 1) != 0) { rxBytes = 0; } regs[offset / 4] = value & ~1u; break;
            case IpTxFcr: regs[offset / 4] = value & ~1u; break;
            case Sts0:
            case IpRxFsts: break;
            default: regs[offset / 4] = value; break;
            }
        }

        private void Run()
        {
            uint first = regs[Lut / 4 + ((regs[IpCr1 / 4] >> 16) & 0xF) * 4] & 0xFFFF;
            uint at = regs[IpCr0 / 4], n = regs[IpCr1 / 4] & 0xFFFF;
            if(first >> 10 != 1)   // CMD_SDR
            {
                this.Log(LogLevel.Warning, "IP command of a sequence that does not start with a command: 0x{0:X4}", first);
                regs[Intr / 4] |= 1u << 3;
                return;
            }
            switch(first & 0xFF)
            {
            case 0x06: writeEnabled = true; break;
            case 0x04: writeEnabled = false; break;
            case 0x05:
                Array.Clear(rx, 0, rx.Length);
                rx[0] = (byte)(writeEnabled ? 2 : 0);
                rxBytes = (int)Math.Min(n, 128);
                regs[Intr / 4] |= 1u << 5;
                break;
            case 0x20: Erase(at, 0x1000); break;
            case 0x52: Erase(at, 0x8000); break;
            case 0xD8: Erase(at, 0x10000); break;
            case 0x02:
            case 0x32: Program(at, Math.Min(n, 128)); break;
            default: this.Log(LogLevel.Warning, "flash command 0x{0:X2} is not modelled", first & 0xFF); break;
            }
            regs[Intr / 4] |= 1;
        }

        private bool Allowed(uint at)
        {
            var ok = writeEnabled && at < flashSize;
            if(!ok) { this.Log(LogLevel.Warning, "flash command at 0x{0:X} without a write enable or outside the flash: nothing happens", at); }
            writeEnabled = false;   // each operation needs its own
            return ok;
        }

        private void Erase(uint at, uint size)
        {
            if(!Allowed(at)) { return; }
            var blank = new byte[size];
            Array.Fill(blank, (byte)0xFF);
            machine.SystemBus.WriteBytes(blank, flashBase + (at & ~(size - 1)));
            this.Log(LogLevel.Info, "flash erase 0x{0:X8} 0x{1:X}", flashBase + (at & ~(size - 1)), size);   // counted by simora/flashwear.py
            if(machine.TryGetByName("sysbus.flashKeep", out IDoubleWordPeripheral keep))   // a power cut is waiting for an erase (FlashKeep.cs)
            {
                keep.WriteDoubleWord(0, (uint)size);
                keep.WriteDoubleWord(4, (uint)(flashBase + (at & ~(size - 1))));
            }
        }

        private void Program(uint at, uint n)
        {
            if(!Allowed(at)) { return; }
            for(uint k = 0; k < n; k++)
            {
                ulong a = flashBase + ((at & ~0xFFu) | ((at + k) & 0xFF));   // wraps inside the page
                machine.SystemBus.WriteByte(a, (byte)(machine.SystemBus.ReadByte(a) & tx[k]));
            }
        }

        private readonly IMachine machine;
        private readonly ulong flashBase;
        private readonly uint flashSize;
        private readonly uint[] regs = new uint[0xC0];
        private readonly byte[] tx = new byte[128], rx = new byte[128];
        private int rxBytes;
        private bool unlocked, keyed, writeEnabled;

        private const long Mcr0 = 0, Intr = 0x14, LutKey = 0x18, LutCr = 0x1C, IpCr0 = 0xA0, IpCr1 = 0xA4, IpCmd = 0xB0, IpRxFcr = 0xB8, IpTxFcr = 0xBC,
                           Sts0 = 0xE0, IpRxFsts = 0xF0, Rfdr = 0x100, Tfdr = 0x180, Lut = 0x200;
    }
}
