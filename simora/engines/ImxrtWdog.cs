// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT watchdog WDOG1 and the SRC reset status register, for Renode (Verino's vr::reset_reason and
// vr::watchdog on the MIMXRT1064). Renode's platform has WDOG1..3 as a Python ticker stub and SRC only as a tag,
// so a watchdog could neither bite nor leave a reason behind. renode.py loads this file with `include @ImxrtWdog.cs`,
// replaces wdog1 and adds
//   src: Timers.SimoraImxrtSrc @ sysbus 0x400F8000
//   wdog1: Timers.SimoraImxrtWdog @ sysbus 0x400B8000
// and calls `sysbus.src Attach` once the platform is loaded (the NVIC exists by then).
//
// SRC: only SRSR (offset 0x8) is modelled. Bit 0 IPP_RESET_B (power-on), bit 1 LOCKUP_SYSRESETREQ (software restart
// through SCB AIRCR.SYSRESETREQ, hooked on the NVIC), bit 4 WDOG_RST_B (WDOG1 or WDOG2). The bits are write-1-to-clear
// and survive machine resets, as on the chip. Names and bit positions: NXP MCUXpresso SDK fsl_src.h; whether a
// SYSRESETREQ really lands in bit 1 on the RT1064 is the SDK header's word (its field is called LOCKUP_SYSRESETREQ),
// not checked on a board.
// WDOG1 (16-bit registers): WCR 0x0 (WT 15:8, WDE bit 2; reset value 0x0030), WSR 0x2 (0x5555 then 0xAAAA reloads),
// WRSR 0x4 (POR bit 4, TOUT bit 1, SFTW bit 0: how the last reset came, 0 after a SYSRESETREQ), WICR 0x6, WMCR 0x8 (reset value 1). The timeout is (WT + 1) * 0.5 s from the moment WDE is set;
// when it expires SRSR bit 4 is set and the machine restarts. A machine reset stops it.
// WCR with SRS (bit 4) 0 resets at once. Not modelled: the interrupt before reset, power-down counter, WDOG2 and the RTWDOG (WDOG3), WCR write-once rules.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraImxrtSrc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtSrc(IMachine machine)
        {
            this.machine = machine;
            srsr = 1;   // power-on
        }

        public long Size => 0x4000;

        public void Reset()
        {
            // SRSR keeps its bits across a reset: nothing to clear
        }

        public void Attach()
        {
            if(machine.TryGetByName("sysbus.nvic", out IBusPeripheral nvic))
            {
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(nvic, (v, off) =>
                {
                    if(off == AircrOffset && (v >> 16) == 0x05FA && (v & SysResetReq) != 0)
                    {
                        srsr = 2;
                        Cause = 0;
                    }
                    return v;
                });
            }
            else
            {
                this.Log(LogLevel.Warning, "no sysbus.nvic: software restart reason not modelled");
            }
        }

        public ushort Cause { get; private set; } = 0x10;   // WDOG1's WRSR

        public void SetWatchdogReset(bool software)
        {
            srsr = 0x10;
            Cause = (ushort)(software ? 0x01 : 0x02);
        }

        public uint ReadDoubleWord(long offset)
        {
            return offset == 0x8 ? srsr : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x8)
            {
                srsr &= ~value;
            }
        }

        private readonly IMachine machine;
        private uint srsr;
        private const long AircrOffset = 0xD0C;
        private const uint SysResetReq = 1u << 2;
    }

    public class SimoraImxrtWdog : IWordPeripheral, IKnownSize
    {
        public SimoraImxrtWdog(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 2, this, "simora-wdog", 2, Direction.Descending,
                                   false, WorkMode.OneShot, true, false, 1);   // 2 Hz: one count per 0.5 s
            timer.LimitReached += () => Expired(false);
            Reset();
        }

        public long Size => 0x4000;

        public void Reset()
        {
            timer.Enabled = false;
            wcr = 0x0030;
            wmcr = 1;
            wicr = 0;
            service = 0;
        }

        public ushort ReadWord(long offset)
        {
            switch(offset)
            {
            case 0x0: return wcr;
            case 0x4: return machine.TryGetByName("sysbus.src", out SimoraImxrtSrc src) ? src.Cause : (ushort)0;
            case 0x6: return wicr;
            case 0x8: return wmcr;
            default: return 0;
            }
        }

        public void WriteWord(long offset, ushort value)
        {
            switch(offset)
            {
            case 0x0:
                wcr = value;
                if((value & 0x10) == 0)
                {
                    Expired(true);
                    break;
                }
                if((value & 4) != 0 && !timer.Enabled)
                {
                    Load();
                    timer.Enabled = true;
                }
                break;
            case 0x2:
                if(value == 0x5555)
                {
                    service = 1;
                }
                else if(value == 0xAAAA && service == 1)
                {
                    service = 0;
                    if(timer.Enabled)
                    {
                        Load();
                    }
                }
                else
                {
                    service = 0;
                }
                break;
            case 0x6: wicr = value; break;
            case 0x8: wmcr = value; break;
            }
        }

        private void Load()
        {
            timer.Limit = (ulong)(((wcr >> 8) & 0xFF) + 1);
            timer.ResetValue();
        }

        private void Expired(bool software)
        {
            if(machine.TryGetByName("sysbus.src", out SimoraImxrtSrc src))
            {
                src.SetWatchdogReset(software);
            }
            else
            {
                this.Log(LogLevel.Warning, "no sysbus.src: reset reason lost");
            }
            this.Log(LogLevel.Info, software ? "WDOG1: software reset" : "WDOG1 expired: reset");
            machine.RequestReset();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private ushort wcr, wmcr, wicr;
        private int service;
    }
}
