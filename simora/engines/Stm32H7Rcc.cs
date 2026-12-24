// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32H742/743/750/753 reset and clock control (RCC, RM0433 chapter 8) for Renode, whose STM32H7_RCC drops the enable
// bits of units it has no model for (SPI1EN, SPI2EN ... read back 0, so a driver that checks them, and Simora's clock check, see a unit
// without its clock). renode.py puts it in the platform copy:
//   rcc: Miscellaneous.SimoraStm32H7Rcc @ sysbus 0x58024400
//
// Registers keep what is written. Ready at once: CR HSIRDY = HSION (and HSIDIVF, D1CKRDY, D2CKRDY), CSIRDY = CSION, HSI48RDY = HSI48ON,
// HSERDY = HSEON, PLLxRDY = PLLxON; CFGR SWS follows SW; BDCR LSERDY = LSEON; CSR LSIRDY = LSION. The CPU's own copies of the reset
// flags and enables (C1_RSR at 0x130 up to C1_APB4LPENR) are the registers at 0x60 below. RSR reads the power-on flags; RMVF clears
// them (the IWDG model, `h7: true`, takes them over).
// Not modelled: clock frequencies (the scenario's systick_hz and timer_hz), clock security, the MCO, interrupts (CIER/CIFR), peripheral
// resets (xRSTR do nothing).
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32H7Rcc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32H7Rcc(IMachine machine)
        {
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            regs = new uint[0x100];
            regs[Cr / 4] = 0x00000001;            // HSION
            regs[0x28 / 4] = 0x02020200;          // PLLCKSELR
            regs[0x2C / 4] = 0x01FF0000;          // PLLCFGR
            regs[0x30 / 4] = regs[0x38 / 4] = regs[0x40 / 4] = 0x01010280;   // PLLxDIVR
            regs[0xF4 / 4] = 0x00010000;          // APB4ENR: RTCAPBEN
            regs[Rsr / 4] = PowerOn;
        }

        public uint ReadDoubleWord(long offset)
        {
            offset = At(offset);
            var v = regs[offset / 4];
            switch(offset)
            {
            case Cr:
                v &= ~0x2A00E124u;
                v |= (v & 1) << 2 | (v & 1) << 5 | (v & 1u << 7) << 1 | (v & 1u << 12) << 1 | 3u << 14;
                return v | (v & 0x15010000) << 1;   // HSERDY, PLL1RDY, PLL2RDY, PLL3RDY
            case Cfgr:
                return (v & ~0x38u) | (v & 7) << 3;
            case Bdcr:
            case Csr:
                return (v & ~2u) | (v & 1) << 1;
            default:
                return v;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            offset = At(offset);
            if(offset == Rsr)
            {
                if((value & 1u << 16) != 0)       // RMVF; the flags themselves are read only
                {
                    regs[Rsr / 4] = 0;
                }
                return;
            }
            regs[offset / 4] = value;
        }

        private static long At(long offset) => offset >= 0x130 && offset < 0x190 ? offset - 0x60 : offset & 0x3FC;

        private uint[] regs;
        private const long Cr = 0x00, Cfgr = 0x10, Bdcr = 0x70, Csr = 0x74, Rsr = 0xD0;
        private const uint PowerOn = 0x00FE0000;
    }
}
