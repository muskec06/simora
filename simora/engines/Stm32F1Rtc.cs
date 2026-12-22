// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32F1 RTC (RM0008 chapter 18: a 32-bit counter with an alarm) for Renode, which has none for the F1.
// renode.py loads this file with `include @Stm32F1Rtc.cs`; the generated platform has
//   rtc: Timers.SimoraStm32F1Rtc @ sysbus 0x40002800
//       IRQ -> nvic@41 | exti@17 | pwr@1       (RTC_Alarm: EXTI line 17)
//
// The counter runs at fck / (PRL + 1) from virtual time (fck = the LSI, 40 kHz). PRL, CNT and ALR are written only
// in configuration mode (CRL.CNF), the write completes at once (RTOFF reads 1). CRL.ALRF is set when CNT reaches ALR
// (also on a counter write that lands on it) and stays until the firmware clears it (rc_w0); IRQ is high while
// ALRF and CRH.ALRIE are set. CRL.RSF reads 1. All state is kept over a machine reset (the RTC sits in the backup
// domain), so a STANDBY wake-up (Stm32F4Pwr.cs with rtcIsr: -1) still finds ALRF set. Not modelled: the seconds and
// overflow flags and interrupts, the divider readback (DIV reads 0).
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraStm32F1Rtc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32F1Rtc(IMachine machine, uint rtcClockHz = 40000)
        {
            this.machine = machine;
            this.fck = rtcClockHz;
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 1000, this, "alarm", 1, Direction.Descending, false, WorkMode.OneShot, true);
            timer.LimitReached += () => { crl |= CrlAlrf; Update(); };
        }

        public GPIO IRQ { get; }

        public long Size => 0x400;

        public void Reset()
        {
            Update();   // backup domain: only the output line is driven again
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return crh;
            case 0x04: return crl | CrlRsf | CrlRtoff;
            case 0x18: return Cnt() >> 16;
            case 0x1C: return Cnt() & 0xFFFF;
            case 0x20: return alr >> 16;
            case 0x24: return alr & 0xFFFF;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            value &= 0xFFFF;
            switch(offset)
            {
            case 0x00:
                crh = value & 7;
                Update();
                break;
            case 0x04:
                {
                    uint flags = (crl & value & (CrlAlrf | 0x5)) | (crl & ~0x7u);   // flags: written 0 clears
                    bool wasCnf = (crl & CrlCnf) != 0;
                    crl = (flags & 0x7) | (value & CrlCnf);
                    if(wasCnf && (value & CrlCnf) == 0)
                    {
                        Arm();
                    }
                    Update();
                }
                break;
            case 0x08: if(Cnf()) { prl = (prl & 0xFFFF) | ((value & 0xF) << 16); } break;
            case 0x0C: if(Cnf()) { prl = (prl & 0xF0000) | value; } break;
            case 0x18: if(Cnf()) { SetCnt((Cnt() & 0xFFFF) | (value << 16)); } break;
            case 0x1C: if(Cnf()) { SetCnt((Cnt() & 0xFFFF0000) | value); } break;
            case 0x20: if(Cnf()) { alr = (alr & 0xFFFF) | (value << 16); } break;
            case 0x24: if(Cnf()) { alr = (alr & 0xFFFF0000) | value; } break;
            }
        }

        private bool Cnf() => (crl & CrlCnf) != 0;

        private double Rate() => (double)fck / (prl + 1);

        private double NowSeconds() => (double)machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds / 1e6;

        private uint Cnt() => (uint)(cntBase + (ulong)((NowSeconds() - since) * Rate()));

        private void SetCnt(uint v)
        {
            cntBase = v;
            since = NowSeconds();
        }

        // (Re)start the one-shot to the alarm: ticks from now to ALR, 2^32 when they are equal.
        private void Arm()
        {
            SetCnt(Cnt());   // keep the count over a prescaler change
            timer.Enabled = false;
            uint ticks = unchecked(alr - Cnt());
            if(ticks == 0) { ticks = 0xFFFFFFFF; }
            timer.Frequency = (ulong)System.Math.Max(1.0, Rate());
            timer.Limit = ticks;
            timer.ResetValue();
            timer.Enabled = true;
        }

        private void Update()
        {
            IRQ.Set((crl & CrlAlrf) != 0 && (crh & CrhAlrie) != 0);
        }

        private readonly IMachine machine;
        private readonly uint fck;
        private readonly LimitTimer timer;
        private uint crh, crl, prl = 0x7FFF, alr = 0xFFFFFFFF, cntBase;
        private double since;

        private const uint CrhAlrie = 1u << 1;
        private const uint CrlAlrf = 1u << 1, CrlRsf = 1u << 3, CrlCnf = 1u << 4, CrlRtoff = 1u << 5;
    }
}
