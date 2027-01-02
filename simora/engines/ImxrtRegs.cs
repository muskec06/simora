// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT1064 registers that only have to keep what the firmware writes. Renode answers IOMUXC reads with a value that
// flips at every read, and the CCM clock gates are plain tags. ChipSetup.cs reads both to tell whether a bus has its
// pads and its clock. Loaded with `include @ImxrtRegs.cs`:
//   iomuxc: Miscellaneous.SimoraImxrtRegs @ sysbus <0x401F8000, +0x4000>
//       size: 0x4000; resetValue: 0
//   ccgr: Miscellaneous.SimoraImxrtRegs @ sysbus <0x400FC068, +0x20>
//       size: 0x20; resetValue: 0xFFFFFFFF
// The clock gates are all open after a reset. The pads' own reset values are not modelled (they read 0, and most are in
// GPIO mode, ALT5, on the chip): no bus signal is routed at reset either way as far as NXP's pin data tells.
//   ccmAnalog: Miscellaneous.SimoraImxrtAnalog @ sysbus 0x400D8000
// The PLLs (CCM_ANALOG), each with its set, clear and toggle address: NXP's SDK waits for LOCK, and works the UARTs' clock out from PLL_USB1. A powered PLL is locked at
// once. After the boot ROM PLL_USB1 runs at 480 MHz (Zephyr relies on it) and PLL_SYS at 528 MHz, as Renode's tag had it; the others read 0. (Renode's stand-in gives another value at every read: Zephyr's UART clock was 0 Hz by it.) The crystal is steady.
//   ccm: Miscellaneous.SimoraImxrtCcm @ sysbus 0x400FC000
//       analog: ccmAnalog
// The clock tree (CCM) below the gates, worked out as fsl_clock.c of NXP's SDK does (CLOCK_GetPeriphClkFreq, CLOCK_GetIpgFreq, CLOCK_GetPerClkFreq). From the firmware's
// first write to the core's path (CACRR, CBCDR, CBCMR) SysTick and the cycle counter run at its rate, and from the first write to CSCMR1 the PIT at PERCLK's. Before that, and with
// `Tell` (systick_hz and pit_hz of the board), they keep the rate they were given: a firmware that leaves the tree alone runs at what the boot ROM set, which is not modelled.
// Reset values: CBCDR as Renode's tag had it; the PFDs from memory (they agree with the dividers in NXP's clock_config.c of this board); the others read 0.
// The instructions per second do not follow.
using System;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraImxrtRegs : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtRegs(int size, uint resetValue)
        {
            this.resetValue = resetValue;
            values = Enumerable.Repeat(resetValue, size / 4).ToArray();
        }

        public long Size => values.Length * 4;

        public uint ReadDoubleWord(long offset) => values[offset / 4];

        public void WriteDoubleWord(long offset, uint value)
        {
            values[offset / 4] = value;
        }

        public void Reset()
        {
            for(var i = 0; i < values.Length; i++)
            {
                values[i] = resetValue;
            }
        }

        private readonly uint resetValue;
        private readonly uint[] values;
    }

    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraImxrtAnalog : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtAnalog()
        {
            Reset();
        }

        public long Size => 0x4000;

        public void Reset()
        {
            System.Array.Clear(values, 0, values.Length);
            values[0x10 / 16] = 0x3000;      // PLL_USB1: POWER, ENABLE
            values[0x30 / 16] = 0x2001;      // PLL_SYS: ENABLE, 24 MHz x 22
            values[0x60 / 16] = 0x12;        // PLL_SYS_DENOM
            values[0xF0 / 16] = 0x1311100C;  // PFD_480
            values[0x100 / 16] = 0x1018101B; // PFD_528
        }

        public uint ReadDoubleWord(long offset)
        {
            var n = offset / 16;
            if(n >= values.Length) { return 0; }
            var value = values[n];
            switch(n * 16)
            {
            case 0x10: case 0x20: return value | ((value & 0x1000) != 0 ? Lock : 0);          // POWER
            case 0x00: case 0x30: case 0x70: case 0xA0: case 0xE0: return value | ((value & 0x1000) == 0 ? Lock : 0);   // POWERDOWN
            case 0x150: return value | 0x8000;                                                // OSC_XTALOK
            case 0x270: return value | 0x10000;                                               // XTALOSC_PWRUP_STAT
            default: return value;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var n = offset / 16;
            if(n >= values.Length) { return; }
            switch(offset & 0xC)
            {
            case 0x0: values[n] = value; break;
            case 0x4: values[n] |= value; break;
            case 0x8: values[n] &= ~value; break;
            default: values[n] ^= value; break;
            }
            values[n] &= ~(n * 16 < 0xF0 ? Lock : 0);
            Changed?.Invoke();
        }

        public event System.Action Changed;

        public double PllArm => Pll(0x00, (values[0] & 0x7F) / 2.0);

        public double PllUsb1 => Pll(0x10, (values[1] & 0x2) != 0 ? 22 : 20);

        public double PllSys => Pll(0x30, ((values[3] & 0x1) != 0 ? 22 : 20) + (values[6] != 0 ? (double)values[5] / values[6] : 0));

        public double PfdSys(int n)
        {
            var at = values[0x10] >> (8 * n);
            return (at & 0x80) != 0 || (at & 0x3F) == 0 ? 0 : PllSys * 18 / (at & 0x3F);
        }

        private double Pll(int at, double times)
        {
            var value = values[at / 16];
            if((value & 0x2000) == 0) { return 0; }                       // ENABLE
            if((value & 0x10000) != 0) { return 24000000; }               // BYPASS
            return (ReadDoubleWord(at) & Lock) != 0 ? 24000000 * times : 0;
        }

        private const uint Lock = 1u << 31;
        private readonly uint[] values = new uint[0x28];
    }

    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraImxrtCcm : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtCcm(IMachine machine, SimoraImxrtAnalog analog)
        {
            this.machine = machine;
            this.analog = analog;
            analog.Changed += Retune;
            Reset();
        }

        public long Size => 0x68;

        public void Reset()
        {
            Array.Clear(values, 0, values.Length);
            values[0x14 / 4] = 0x000A8200;
            coreSet = perSet = false;
            core = per = 0;
        }

        public void Tell(bool coreTold, bool perTold)
        {
            this.coreTold = coreTold;
            this.perTold = perTold;
        }

        public uint ReadDoubleWord(long offset)
        {
            return values[offset / 4] | (offset == 0x08 ? 0x20u : 0);     // CSR: COSC_READY; CDHIPR (0x48): no divider is waiting
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x08 || offset == 0x48) { return; }
            values[offset / 4] = value;
            coreSet |= offset == 0x10 || offset == 0x14 || offset == 0x18;
            perSet |= offset == 0x1C;
            Retune();
        }

        public double CoreHz
        {
            get
            {
                var cbcdr = values[0x14 / 4];
                var cbcmr = values[0x18 / 4];
                double hz;
                if((cbcdr & 0x02000000) != 0)                             // PERIPH_CLK_SEL: periph_clk2
                {
                    var from = (cbcmr >> 12) & 3;
                    hz = (from == 0 ? ((values[0x0C / 4] & 1) != 0 ? 24000000 : analog.PllUsb1) : from == 3 ? 0 : 24000000) / (((cbcdr >> 27) & 7) + 1);
                }
                else
                {
                    switch((cbcmr >> 18) & 3)                             // PRE_PERIPH_CLK_SEL
                    {
                    case 0: hz = analog.PllSys; break;
                    case 1: hz = analog.PfdSys(2); break;
                    case 2: hz = analog.PfdSys(0); break;
                    default: hz = analog.PllArm / ((values[0x10 / 4] & 7) + 1); break;
                    }
                }
                return hz / (((cbcdr >> 10) & 7) + 1);                    // AHB_PODF
            }
        }

        public double PerHz
        {
            get
            {
                var cscmr1 = values[0x1C / 4];
                return ((cscmr1 & 0x40) != 0 ? 24000000 : CoreHz / (((values[0x14 / 4] >> 8) & 3) + 1)) / ((cscmr1 & 0x3F) + 1);
            }
        }

        private void Retune()
        {
            var hz = Math.Round(CoreHz);
            if(coreSet && !coreTold && hz != core && hz >= 1)             // 0 in the middle of a switch: the chip would stand still, which a PLL that locks at once hides
            {
                core = hz;
                if(machine.TryGetByName("sysbus.nvic", out IPeripheral nvic)) { nvic.GetType().GetProperty("Frequency").SetValue(nvic, (ulong)hz); }
                if(machine.TryGetByName("sysbus.dwt", out IPeripheral dwt)) { dwt.GetType().GetMethod("Clock").Invoke(dwt, new object[] { (ulong)hz }); }
                this.Log(LogLevel.Debug, "core {0} Hz", hz);
            }
            hz = Math.Round(PerHz);
            if(perSet && !perTold && hz != per && hz >= 1)
            {
                per = hz;
                if(machine.TryGetByName("sysbus.pit", out IPeripheral pit)) { pit.GetType().GetMethod("Clock").Invoke(pit, new object[] { (ulong)hz }); }
                this.Log(LogLevel.Debug, "perclk {0} Hz", hz);
            }
        }

        private bool coreSet, perSet, coreTold, perTold;
        private double core, per;
        private readonly IMachine machine;
        private readonly SimoraImxrtAnalog analog;
        private readonly uint[] values = new uint[0x68 / 4];
    }
}
