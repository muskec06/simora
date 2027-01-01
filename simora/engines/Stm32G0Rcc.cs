// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32G0 reset and clock control (RCC, RM0444 chapter 5), for Renode. stm32g0.repl has a Python stub
// that answers PLLCFGR, the enable registers and CSR with the clock-switch status, so HAL_RCC_GetSysClockFreq
// computed 0 Hz after a PLL start (and SystemCoreClock, the SysTick reload and every baud rate with it).
// renode.py loads this file with `include @Stm32G0Rcc.cs` and puts it in a copy of the platform:
//   rcc: Miscellaneous.SimoraStm32G0Rcc @ sysbus 0x40021000
//
// Registers keep what is written (reset values from RM0444). Oscillators are ready as soon as they are
// enabled: CR HSIRDY = HSION, HSERDY = HSEON, PLLRDY = PLLON; CFGR SWS follows SW; BDCR LSERDY = LSEON; CSR
// LSIRDY = LSION. CSR's reset flags read PWRRSTF + PINRSTF after power-on; RMVF clears them.
// Not modelled: clock security, the MCO, interrupts (CIER/CIFR/CICR), peripheral resets (xRSTR do nothing).
//
// STM32C0 (`c0: true`, RM0490 chapter 6): the same map without PLLCFGR, HSI48 with a divider in CR (reset / 4), CSR1 (LSE, RTC)
// and CSR2 (LSI, reset flags) at the offsets of BDCR and CSR. The divider is kept, not applied: clocks come from the platform.
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32G0Rcc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32G0Rcc(IMachine machine, bool c0 = false)
        {
            this.c0 = c0;
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            regs = new uint[0x100];
            if(c0)
            {
                regs[Cr / 4] = 0x00001540;                 // HSION, HSIRDY, HSIDIV / 4 (12 MHz), HSIKERDIV / 3
                regs[Csr / 4] = (1u << 27) | (1u << 26);   // CSR2: PWRRSTF, PINRSTF
                return;
            }
            regs[Cr / 4] = 0x00000500;       // HSION, HSIRDY
            regs[Icscr / 4] = 0x00000040;
            regs[Pllcfgr / 4] = 0x00001000;  // PLLN = 16
            regs[Csr / 4] = (1u << 27) | (1u << 26);   // PWRRSTF, PINRSTF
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
                    v &= ~((1u << 10) | (1u << 17) | 1u << 23 | (c0 ? 0 : 1u << 25));
                    v |= ((v >> 8) & 1) << 10 | ((v >> 16) & 1) << 17
                         | ((v >> 22) & 1) << 23 | (c0 ? 0 : ((v >> 24) & 1) << 25);   // HSI48RDY (C0: HSIUSB48RDY), G0: PLLRDY
                    break;
                case Cfgr:
                    v = (v & ~(7u << 3)) | (v & 7) << 3;
                    break;
                case Bdcr:
                    v = (v & ~2u) | (v & 1) << 1;
                    break;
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
                uint flags = (value & (1u << 23)) != 0 ? 0 : regs[Csr / 4] & 0xFF000000u;   // RMVF
                regs[Csr / 4] = (value & 0x00FFFFFFu & ~(1u << 23)) | flags;
                return;
            }
            regs[offset / 4] = value;
        }

        private readonly bool c0;
        private uint[] regs;
        private const long Cr = 0x00, Icscr = 0x04, Cfgr = 0x08, Pllcfgr = 0x0C, Bdcr = 0x5C, Csr = 0x60;
    }
}
