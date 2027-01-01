// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32 independent watchdog (IWDG, RM0383 chapter 18) and the reset flags in RCC->CSR, for Renode.
// Renode's STM32_IndependentWatchdog restarts the machine, but its STM32F4_RCC keeps CSR's reset flags as they
// were at power-on, so firmware could not tell a watchdog or software restart from a power-on (Verino's
// vr::reset_reason). renode.py loads this file with `include @Stm32Iwdg.cs`, puts it in a copy of the platform
//   iwdg: Timers.SimoraStm32Iwdg @ sysbus 0x40003000
// and calls `sysbus.iwdg Attach` once the platform is loaded (the RCC and NVIC exist by then).
//
// IWDG: KR 0xCCCC starts it (it cannot be stopped), 0xAAAA reloads it, 0x5555 unlocks PR and RLR; SR is always
// 0 (the new prescaler and reload take effect at once instead of after ~5 LSI clocks). Counts at `frequency`
// (the LSI, 32 kHz) / (4 << PR) from RLR down to 0, then restarts the machine. A machine reset stops it.
// Reset flags (CSR bits 24..31) live here, as they survive resets on the chip: power-on gives PORRSTF, BORRSTF
// and PINRSTF; a watchdog restart IWDGRSTF + PINRSTF; SCB AIRCR.SYSRESETREQ SFTRSTF + PINRSTF (the chip drives
// NRST low on every internal reset). RMVF clears them. Reads of RCC CSR get these bits in place of Renode's.
// G0 (`g0: true` in the platform): CSR at RCC + 0x60, RMVF is bit 23, and power-on sets PWRRSTF (bit 27) and
// PINRSTF (bit 25 is OBLRSTF there). F1 (`f1: true`): CSR at RCC + 0x24, no BORRSTF. L4 (`l4: true`): as G0 but
// CSR at RCC + 0x94 (bit 27 is BORRSTF there, set at power-on).
// H7 (`h7: true`): RCC_RSR at RCC + 0xD0, the same flags at other places and RMVF at bit 16 (RM0433).
// Not modelled: the window watchdog, the low-power reset, IWDG freeze in debug (DBGMCU), the hardware watchdog
// option bit.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraStm32Iwdg : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32Iwdg(IMachine machine, ulong frequency = 32000, bool g0 = false, bool f1 = false, bool l4 = false, bool h7 = false)
        {
            this.machine = machine;
            this.h7 = h7;
            RccCsr = h7 ? 0xD0 : l4 ? 0x94 : g0 ? 0x60 : f1 ? 0x24 : 0x74;
            Rmvf = h7 ? 1u << 16 : g0 || l4 ? 1u << 23 : 1u << 24;
            atPowerOn = g0 || f1 || l4 ? PorRstf | PinRstf : PorRstf | BorRstf | PinRstf;
            PowerOn();
            timer = new LimitTimer(machine.ClockSource, frequency, this, "simora-iwdg", 0xFFF, Direction.Descending,
                                   false, WorkMode.OneShot, true, true, 4);
            timer.LimitReached += Expired;
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            timer.Enabled = false;
            pr = 0;
            rlr = 0xFFF;
            unlocked = false;
        }

        // After the platform is loaded, and again after a snapshot, which has no hooks (renode.py): the hooks on RCC CSR and SCB AIRCR.
        public void Attach()
        {
            if(machine.TryGetByName("sysbus.rcc", out IBusPeripheral rcc))
            {
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(rcc, (v, off) => RccRead(off, v));
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(rcc, (v, off) => { RccWrite(off, v, 0xFFFFFFFF); return v; });
            }
            else
            {
                this.Log(LogLevel.Warning, "no sysbus.rcc: reset flags not modelled");
            }
            if(machine.TryGetByName("sysbus.nvic", out IBusPeripheral nvic))
            {
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(nvic, (v, off) =>
                {
                    if(off == AircrOffset && (v >> 16) == 0x05FA && (v & SysResetReq) != 0)
                    {
                        flags = SftRstf | PinRstf;
                    }
                    return v;
                });
            }
        }

        // A write to the RCC; ClockTree.cs and ClockGate.cs, which watch it too, tell it (Renode keeps one hook per unit).
        public void RccWrite(long offset, uint value, uint lanes)
        {
            if(offset == RccCsr && (value & Rmvf) != 0)
            {
                flags = 0;
            }
        }

        // The same for a read.
        public uint RccRead(long offset, uint value)
        {
            return offset != RccCsr ? value : h7 ? H7Flags() : (value & 0x00FFFFFFu) | flags;
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x4: return pr;
            case 0x8: return rlr;
            default: return 0;   // KR reads 0; SR: updates are done at once
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x0:
                switch(value & 0xFFFF)
                {
                case 0xCCCC:
                    Load();
                    timer.Enabled = true;
                    break;
                case 0xAAAA:
                    unlocked = false;
                    Load();
                    break;
                case 0x5555:
                    unlocked = true;
                    break;
                default:
                    unlocked = false;
                    break;
                }
                break;
            case 0x4:
                if(unlocked)
                {
                    pr = value & 7;
                }
                break;
            case 0x8:
                if(unlocked)
                {
                    rlr = value & 0xFFF;
                }
                break;
            }
        }

        // Flags of RSR in the order of the bits here: BOR, PIN, POR, SFT, IWDG1. CPURSTF (17) comes with every reset, D1RSTF and D2RSTF
        // (19, 20) at power-on only.
        private uint H7Flags()
        {
            uint v = flags == 0 ? 0 : 1u << 17;
            for(var i = 0; i < h7Bits.Length; ++i)
            {
                v |= (flags >> (25 + i) & 1) << h7Bits[i];
            }
            return (flags & PorRstf) != 0 ? v | 3u << 19 : v;
        }

        private void Load()
        {
            timer.Divider = (uint)(4 << (int)Math.Min(pr, 6u));
            timer.Limit = rlr + 1;   // down to 0 from RLR: RLR + 1 counts
            timer.ResetValue();
        }

        public void PowerOn()       // also after a power-down reset (Stm32Supply.cs)
        {
            flags = atPowerOn;
        }

        private void Expired()
        {
            flags = IwdgRstf | PinRstf;
            this.Log(LogLevel.Info, "IWDG expired: reset");
            machine.RequestReset();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private uint pr, rlr;
        private bool unlocked;
        private uint flags;
        private readonly uint atPowerOn;

        private readonly bool h7;
        private static readonly int[] h7Bits = { 21, 22, 23, 24, 26 };
        private readonly long RccCsr;
        private readonly uint Rmvf;
        private const long AircrOffset = 0xD0C;
        private const uint BorRstf = 1u << 25, PinRstf = 1u << 26, PorRstf = 1u << 27;
        private const uint SftRstf = 1u << 28, IwdgRstf = 1u << 29;
        private const uint SysResetReq = 1u << 2;
    }
}
