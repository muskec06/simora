// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32L4 reset and clock control (RCC, RM0351 chapter 6), for Renode, which has no L4 RCC model. Put in
// generated L4 platforms (simora/stm32gen.py):
//   rcc: Miscellaneous.SimoraStm32L4Rcc @ sysbus 0x40021000
//   rcc: Miscellaneous.SimoraStm32L4Rcc @ sysbus 0x40021000   g4: true   (STM32G4, RM0440 chapter 7: the same map
//       for the registers modelled here; no MSI, HSI16 on and selected after reset, one PLL)
//
// Registers keep what is written (reset values from RM0351: MSI on at 4 MHz). Oscillators are ready as soon as
// they are enabled: CR MSIRDY = MSION, HSIRDY = HSION, HSERDY = HSEON, PLLRDY = PLLON, PLLSAIxRDY = PLLSAIxON;
// CFGR SWS follows SW; BDCR LSERDY = LSEON; CSR LSIRDY = LSION; CRRCR HSI48RDY = HSI48ON. CSR's reset flags read
// BORRSTF + PINRSTF after power-on; RMVF clears them (the IWDG model, `l4: true`, takes them over).
// Not modelled: clock security, the MCO, MSI auto-trimming by LSE, interrupts (CIER/CIFR/CICR), peripheral
// resets (xRSTR do nothing).
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32L4Rcc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32L4Rcc(IMachine machine, bool g4 = false)
        {
            this.g4 = g4;
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            regs = new uint[0x100];
            if(g4)
            {
                regs[Cr / 4] = 0x00000500;        // HSION, HSIRDY
                regs[Icscr / 4] = 0x40000000;
                regs[Cfgr / 4] = 0x00000005;      // SW = SWS = HSI16
                regs[Pllcfgr / 4] = 0x00001000;
                regs[Ahb1enr / 4] = 0x00000100;   // FLASHEN
                regs[Csr / 4] = 0x0C000000;       // BORRSTF, PINRSTF
                return;
            }
            regs[Cr / 4] = 0x00000063;        // MSION, MSIRDY, MSIRANGE = 6 (4 MHz)
            regs[Icscr / 4] = 0x10000000;
            regs[Pllcfgr / 4] = 0x00001000;   // PLLN = 16
            regs[Pllsai1 / 4] = 0x00001000;
            regs[Pllsai2 / 4] = 0x00001000;
            regs[Ahb1enr / 4] = 0x00000100;   // FLASHEN
            regs[Csr / 4] = 0x0C000600;       // MSISRANGE = 6, BORRSTF, PINRSTF
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset < 0 || offset >= Size)
            {
                return 0;
            }
            uint v = regs[offset / 4];
            switch(offset)
            {
                case Cr:
                    v &= ~((1u << 1) | (1u << 10) | (1u << 17) | (1u << 25) | (1u << 27) | (1u << 29));
                    v |= (v & 1) << 1 | ((v >> 8) & 1) << 10 | ((v >> 16) & 1) << 17 | ((v >> 24) & 1) << 25
                         | ((v >> 26) & 1) << 27 | ((v >> 28) & 1) << 29;
                    break;
                case Cfgr:
                    v = (v & ~(3u << 2)) | (v & 3) << 2;
                    break;
                case Bdcr:
                case Csr:
                case Crrcr:
                    v = (v & ~2u) | (v & 1) << 1;
                    break;
            }
            return v;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 0 || offset >= Size)
            {
                return;
            }
            if(offset == Csr)
            {
                uint flags = (value & (1u << 23)) != 0 ? 0 : regs[Csr / 4] & 0xFF000000u;   // RMVF
                regs[Csr / 4] = (value & 0x00FFFFFFu & ~(1u << 23)) | flags;
                return;
            }
            regs[offset / 4] = value;
        }

        private readonly bool g4;
        private uint[] regs;
        private const long Cr = 0x00, Icscr = 0x04, Cfgr = 0x08, Pllcfgr = 0x0C, Pllsai1 = 0x10, Pllsai2 = 0x14;
        private const long Ahb1enr = 0x48, Bdcr = 0x90, Csr = 0x94, Crrcr = 0x98;
    }
}
