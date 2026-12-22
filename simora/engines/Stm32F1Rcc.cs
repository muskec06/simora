// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32F1 reset and clock control (RCC, RM0008 chapter 7), for Renode. stm32f103.repl has no RCC model
// (only a tag on CR and an SVD file it downloads at start-up), so HAL_RCC_OscConfig waited for HSERDY / PLLRDY
// and the clock switch status never followed. renode.py loads this file with `include @Stm32F1Rcc.cs` and puts
// it in a copy of the platform:
//   rcc: Miscellaneous.SimoraStm32F1Rcc @ sysbus 0x40021000
//
// Registers keep what is written (reset values from RM0008). Oscillators are ready as soon as they are enabled:
// CR HSIRDY = HSION, HSERDY = HSEON, PLLRDY = PLLON; CFGR SWS follows SW; BDCR LSERDY = LSEON; CSR LSIRDY =
// LSION. CSR's reset flags read PORRSTF + PINRSTF after power-on; RMVF clears them (Stm32Iwdg.cs, when present,
// answers them instead).
// Not modelled: clock security, MCO, the clock interrupt register (CIR), peripheral resets (xRSTR do nothing).
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32F1Rcc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32F1Rcc(IMachine machine)
        {
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            regs = new uint[0x100];
            regs[Cr / 4] = 0x00000083;       // HSION, HSIRDY, HSITRIM 16
            regs[Ahbenr / 4] = 0x00000014;   // SRAM and FLITF clocks
            regs[Csr / 4] = (1u << 27) | (1u << 26);   // PORRSTF, PINRSTF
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
                    v &= ~((1u << 1) | (1u << 17) | (1u << 25));
                    v |= (v & 1) << 1 | ((v >> 16) & 1) << 17 | ((v >> 24) & 1) << 25;
                    break;
                case Cfgr:
                    v = (v & ~(3u << 2)) | (v & 3) << 2;
                    break;
                case Bdcr:
                case Csr:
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
                uint flags = (value & (1u << 24)) != 0 ? 0 : regs[Csr / 4] & 0xFC000000u;   // RMVF
                regs[Csr / 4] = (value & 0x00FFFFFFu & ~(1u << 24)) | flags;
                return;
            }
            regs[offset / 4] = value;
        }

        private uint[] regs;
        private const long Cr = 0x00, Cfgr = 0x04, Ahbenr = 0x14, Bdcr = 0x20, Csr = 0x24;
    }
}
