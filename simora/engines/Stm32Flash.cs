// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32 flash controller for F1 (FPEC, RM0008 chapter 3), G0, L4 and G4 (RM0444, RM0351 and RM0440 chapter 3),
// for Renode. The platforms had FLASH as plain memory (F1, L4) or Renode's STM32F4_FlashController (G0), which
// cannot erase their pages, so vr::Settings had nowhere to keep values. renode.py loads this file with
// `include @Stm32Flash.cs` and the generated platform has
//   flash_controller: Miscellaneous.SimoraStm32Flash @ sysbus 0x40022000
//       layout: "f1" | "f7" (sectors, its own map) | "new" (G0, L4), pageSize: 0x400 | 0x800, flashBase: 0x08000000, bank2Base: 0x08080000 (L4 dual bank), pnbBits: 8 (L4)
//
// What it does: the key sequence unlocks CR (LOCK), CR.LOCK set again locks it; STRT with PER erases one page
// (F1: the page that AR holds; G0/L4: PNB, and BKER for bank 2) by writing 0xFF over it through the bus, then
// SR.EOP is set until written 1; BSY always reads 0. Programming (PG) goes through ordinary writes to the
// flash memory, which stay writable here: the model does not check that a half-word or double-word was erased.
// ACR and the other registers keep what is written (the HAL reads LATENCY back); OPTR and OBR read reset values.
// Not modelled: option-byte programming, mass erase, interrupts, write protection, the F1 prefetch status.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32Flash : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32Flash(IMachine machine, string layout = "new", uint pageSize = 0x800,
                                ulong flashBase = 0x08000000, ulong bank2Base = 0, int pnbBits = 10)
        {
            this.machine = machine;
            f1 = layout == "f1";
            f7 = layout == "f7";
            this.pageSize = pageSize;
            this.flashBase = flashBase;
            this.bank2Base = bank2Base;
            pnbMask = (1u << pnbBits) - 1;
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            regs = new uint[0x100];
            locked = true;
            keyStep = 0;
            if(f1)
            {
                regs[Acr / 4] = 0x30;
                regs[0x1C / 4] = 0x03FFFFFC;                   // OBR: no read protection
                regs[0x20 / 4] = 0xFFFFFFFF;                   // WRPR
            }
            else if(f7)
            {
                regs[0x14 / 4] = 0xFFFFAAFD;                   // OPTCR: nDBANK (one bank), no protection
                regs[0x18 / 4] = 0x00400080;                   // OPTCR1: boot addresses
            }
            else
            {
                regs[0x20 / 4] = bank2Base != 0 ? 0xFFEFF8AAu : 0xFFFFFEAAu;   // OPTR (L4 dual bank has DBANK set)
                regs[0x24 / 4] = 0xFFFFFFFF;
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset < 0 || offset >= Size)
            {
                return 0;
            }
            if(offset == Cr)
            {
                return regs[Cr / 4] | (locked ? LockBit : 0);
            }
            return regs[offset / 4];
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 0 || offset >= Size)
            {
                return;
            }
            if(offset == Keyr)
            {
                Key(value);
            }
            else if(offset == Sr)
            {
                regs[Sr / 4] &= ~(value & (f1 ? 0x34u : f7 ? 0xF3u : 0x0000C3FBu));   // flags clear by writing 1; BSY stays 0
            }
            else if(offset == Cr)
            {
                WriteCr(value);
            }
            else   // OPTKEYR and the rest keep what is written (the option bytes stay locked: nothing programs them)
            {
                regs[offset / 4] = value;
            }
        }

        private void Key(uint value)
        {
            if(!locked)
            {
                return;
            }
            if(keyStep == 0 && value == Key1)
            {
                keyStep = 1;
            }
            else if(keyStep == 1 && value == Key2)
            {
                locked = false;
                keyStep = 0;
            }
            else
            {
                keyStep = 0;
            }
        }

        private void WriteCr(uint value)
        {
            if((value & LockBit) != 0)
            {
                locked = true;
            }
            if(locked)
            {
                return;   // writes to a locked CR are ignored, as on the chip
            }
            uint strt = f1 ? 1u << 6 : 1u << 16;
            uint kept = value & ~strt & ~LockBit;
            regs[Cr / 4] = kept;
            if((value & strt) != 0 && (value & 2) != 0)   // STRT with PER
            {
                ErasePage(value);
                regs[Sr / 4] |= f1 ? 1u << 5 : 1u;       // EOP
            }
        }

        private void ErasePage(uint cr)
        {
            ulong addr;
            if(f7)   // RM0410, one bank: sectors of 4 x 32 KB, 128 KB, then 256 KB
            {
                uint snb = (cr >> 3) & 0xF;
                addr = flashBase + (snb < 5 ? snb * 0x8000u : (snb - 4) * 0x40000u);
                Fill(addr, snb < 4 ? 0x8000u : snb == 4 ? 0x20000u : 0x40000u);
                return;
            }
            if(f1)
            {
                addr = regs[0x14 / 4];
            }
            else
            {
                uint pnb = (cr >> 3) & pnbMask;   // G0: 10 bits; L4: 8 bits, BKER is bit 11
                bool bank2 = (cr & (1u << 11)) != 0 && bank2Base != 0;
                addr = (bank2 ? bank2Base : flashBase) + (ulong)pnb * pageSize;
            }
            Fill(addr & ~(ulong)(pageSize - 1), pageSize);
        }

        private void Fill(ulong addr, uint size)
        {
            var erased = new byte[size];
            Array.Fill(erased, (byte)0xFF);
            machine.SystemBus.WriteBytes(erased, addr);
            this.Log(LogLevel.Info, "flash erase 0x{0:X8} 0x{1:X}", addr, size);   // counted by simora/flashwear.py
            if(machine.TryGetByName("sysbus.flashKeep", out IDoubleWordPeripheral keep))   // a power cut is waiting for an erase (FlashKeep.cs)
            {
                keep.WriteDoubleWord(0, (uint)size);
                keep.WriteDoubleWord(4, (uint)addr);
            }
        }

        private IMachine machine;
        private bool f1, f7;
        private uint pageSize;
        private ulong flashBase;
        private ulong bank2Base;
        private uint pnbMask;
        private uint[] regs;
        private bool locked;
        private int keyStep;

        private const uint Key1 = 0x45670123;
        private const uint Key2 = 0xCDEF89AB;
        private uint LockBit => f1 ? 1u << 7 : 1u << 31;
        private const long Acr = 0x00;
        private long Keyr => f1 || f7 ? 0x04 : 0x08;
        private long Sr => f1 || f7 ? 0x0C : 0x10;
        private long Cr => f1 || f7 ? 0x10 : 0x14;
    }
}
