// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32G0, G4 and C0 RTC (RM0444 chapter 27, "v3": ICSR, SR, SCR; the C0 has alarm A and no wake-up timer) for Renode, which ships only the F4 layout
// (STM32F4_RTC). renode.py loads this file with `include @Stm32G0Rtc.cs`; the generated platform has
//   rtc: Timers.SimoraStm32G0Rtc @ sysbus 0x40002800
//       IRQ -> nvic@2 | pwr@1
//
// What it does: the write-protection keys (WPR 0xCA, 0x53) guard ICSR.INIT, PRER, WUTR, CR, TR and DR; in INIT mode
// TR, DR and PRER are set and the calendar runs from there on virtual time, clocked as by the LSI (32 kHz):
// SSR counts PREDIV_S..0 per second, TR follows (the date stays the one written: sleeps are short); ICSR.INITS is
// set when DR's year is not 0. The wake-up timer (CR.WUTE) counts WUTR+1 ticks of RTCCLK/16, /8, /4, /2 (2, 4, 8,
// 16 kHz) or of ck_spre (1 Hz, with 2^16 added for WUCKSEL 11x), reloads, sets SR.WUTF each time (cleared by
// SCR.CWUTF); IRQ is high while WUTF and CR.WUTIE are set. ICSR.WUTWF reads 1 while WUTE is 0.
// Everything is kept over a machine reset (the RTC sits in the backup domain), so a STANDBY wake-up
// (Stm32LpPwr.cs resets the machine) still finds WUTF set. Alarm A (ALRMAR, ALRMASSR; its date is not
// compared) sets SR.ALRAF at the matching sub-second, IRQ with CR.ALRAIE. Not modelled: alarm B, time stamp, tamper, calibration,
// the shadow registers (reads are live), summer time, the date rolling over midnight.
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraStm32G0Rtc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32G0Rtc(IMachine machine, uint rtcClockHz = 32000)
        {
            this.machine = machine;
            this.fck = rtcClockHz;
            IRQ = new Antmicro.Renode.Core.GPIO();
            prer = (127u << 16) | 255u;
            dr = 0x2101;
            timer = new LimitTimer(machine.ClockSource, 2000, this, "wut", 1, Direction.Descending, false, WorkMode.Periodic, true);
            timer.LimitReached += () => { sr |= SrWutf; UpdateIrq(); };
            alarm = new LimitTimer(machine.ClockSource, 1000000, this, "alarm-a", 1, Direction.Descending, false, WorkMode.OneShot, true);
            alarm.LimitReached += () => { sr |= SrAlraf; UpdateIrq(); ArmAlarm(); };
        }

        public GPIO IRQ { get; }   // output line, wired by the platform file

        public long Size => 0x400;

        public void Reset()
        {
            // backup domain: nothing is reset with the machine, only the output line is driven again
            UpdateIrq();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return Tr();
            case 0x04: return dr;
            case 0x08: return Ssr();
            case 0x0C: return Icsr();
            case 0x10: return prer;
            case 0x14: return wutr;
            case 0x18: return cr;
            case 0x40: return alrmar;
            case 0x44: return alrmassr;
            case 0x50: return sr;
            case 0x54: return Masked();   // MISR
            case 0x58: return Masked();   // SMISR
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x24)
            {
                unlock = value == 0xCA ? 1 : (unlock == 1 && value == 0x53 ? 2 : 0);
                return;
            }
            if(offset == 0x5C)   // SCR
            {
                sr &= ~(value & (SrWutf | SrAlraf));
                UpdateIrq();
                return;
            }
            if(unlock != 2)
            {
                return;   // write protected
            }
            switch(offset)
            {
            case 0x00:
                if(init) { seconds = FromBcd(value); }
                break;
            case 0x04:
                if(init) { dr = value & 0x00FFFF3F; }
                break;
            case 0x0C:
                SetInit((value & IcsrInit) != 0);
                break;
            case 0x10:
                if(init) { prer = value & 0x007FFFFF; }
                break;
            case 0x14:
                if((cr & CrWute) == 0) { wutr = value & 0xFFFF; }
                break;
            case 0x18:
                SetCr(value);
                break;
            case 0x40:
                if((cr & CrAlrae) == 0) { alrmar = value; }   // ICSR.ALRAWF: only while the alarm is off
                break;
            case 0x44:
                if((cr & CrAlrae) == 0) { alrmassr = value & 0x0F007FFF; }
                break;
            }
        }

        private uint Icsr()
        {
            uint v = IcsrRsf | ((cr & CrAlrae) == 0 ? IcsrAlrWf : 0);
            if(init) { v |= IcsrInit | IcsrInitf; }
            if(((dr >> 16) & 0xFF) != 0) { v |= IcsrInits; }
            if((cr & CrWute) == 0) { v |= IcsrWutwf; }
            return v;
        }

        private void SetInit(bool on)
        {
            if(on && !init)
            {
                init = true;
                seconds = Elapsed(out _, out _) + seconds;   // freeze the calendar where it stands
            }
            else if(!on && init)
            {
                init = false;
                startMicros = (double)machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds;
            }
        }

        private void SetCr(uint value)
        {
            bool wasOn = (cr & CrWute) != 0, alarmWasOn = (cr & CrAlrae) != 0;
            cr = value & 0x00FFFFFF;
            if(((cr & CrAlrae) != 0) != alarmWasOn)
            {
                ArmAlarm();
            }
            if((cr & CrWute) != 0 && !wasOn)
            {
                int sel = (int)(cr & 7);
                uint ticks = wutr + 1 + (sel >= 6 ? 0x10000u : 0u);
                timer.Enabled = false;
                timer.Frequency = sel < 4 ? (ulong)(fck / (16u >> sel)) : (ulong)Spre();
                timer.Limit = ticks;
                timer.ResetValue();
                timer.Enabled = true;
            }
            else if((cr & CrWute) == 0 && wasOn)
            {
                timer.Enabled = false;
            }
            UpdateIrq();
        }

        // Looks for the next tick of the calendar that matches alarm A and sets the timer to it.
        private void ArmAlarm()
        {
            alarm.Enabled = false;
            if((cr & CrAlrae) == 0 || init)
            {
                return;
            }
            uint a = ((prer >> 16) & 0x7F) + 1, s = (prer & 0x7FFF) + 1;
            uint done = Elapsed(out uint sub, out _), now = seconds + done;
            int bits = (int)((alrmassr >> 24) & 0xF);
            uint mask = (1u << bits) - 1, h = FromBcd(alrmar & 0x003F7F7F);
            for(uint k = 0; k <= 86400; k++)
            {
                uint t = (now + k) % 86400;
                if(((alrmar & Msk1) == 0 && t % 60 != h % 60) || ((alrmar & Msk2) == 0 && t / 60 % 60 != h / 60 % 60)
                   || ((alrmar & Msk3) == 0 && t / 3600 != h / 3600))
                {
                    continue;
                }
                for(uint p = k == 0 ? sub + 1 : 0; p < s; p++)
                {
                    if((((s - 1 - p) ^ alrmassr) & mask) != 0 || (bits == 0 && p != 0))
                    {
                        continue;
                    }
                    double at = ((double)(done + k) * s + p) * a / fck * 1e6 + startMicros;
                    double left = at - (double)machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds;
                    alarm.Limit = (ulong)System.Math.Max(1.0, System.Math.Ceiling(left));
                    alarm.ResetValue();
                    alarm.Enabled = true;
                    return;
                }
            }
        }

        private uint Masked() => ((cr & CrWutie) != 0 ? sr & SrWutf : 0) | ((cr & CrAlraie) != 0 ? sr & SrAlraf : 0);

        // Rate of ck_spre in Hz (1 for the usual 32 kHz / 128 / 250), rounded.
        private long Spre()
        {
            uint a = ((prer >> 16) & 0x7F) + 1, s = (prer & 0x7FFF) + 1;
            return System.Math.Max(1, (long)fck / (a * s));
        }

        // Whole seconds and the position inside the second (0..PREDIV_S) since INIT was left.
        private uint Elapsed(out uint sub, out uint subMax)
        {
            uint a = ((prer >> 16) & 0x7F) + 1, s = (prer & 0x7FFF) + 1;
            subMax = s - 1;
            if(init) { sub = 0; return 0; }
            double secs = ((double)machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds - startMicros) / 1e6;
            double apre = secs * fck / a;                       // ck_apre ticks
            ulong whole = (ulong)apre;
            sub = (uint)(whole % s);
            return (uint)(whole / s);
        }

        private uint Ssr()
        {
            Elapsed(out uint sub, out uint max);
            return max - sub;
        }

        private uint Tr()
        {
            uint t = (seconds + Elapsed(out _, out _)) % 86400;
            return ToBcd(t / 3600, 16) | ToBcd(t / 60 % 60, 8) | ToBcd(t % 60, 0);
        }

        private static uint ToBcd(uint v, int shift) => (((v / 10) << 4) | (v % 10)) << shift;

        private static uint FromBcd(uint tr)
        {
            uint h = ((tr >> 20) & 3) * 10 + ((tr >> 16) & 15), m = ((tr >> 12) & 7) * 10 + ((tr >> 8) & 15),
                 s = ((tr >> 4) & 7) * 10 + (tr & 15);
            return h * 3600 + m * 60 + s;
        }

        private void UpdateIrq()
        {
            IRQ.Set(Masked() != 0);
        }

        private readonly IMachine machine;
        private readonly uint fck;
        private readonly LimitTimer timer, alarm;
        private uint prer, dr, wutr, cr, sr, seconds, alrmar, alrmassr;
        private double startMicros;
        private bool init;
        private int unlock;

        private const uint CrWute = 1u << 10, CrWutie = 1u << 14, SrWutf = 1u << 2;
        private const uint IcsrInit = 1u << 7, IcsrInitf = 1u << 6, IcsrRsf = 1u << 5, IcsrInits = 1u << 4, IcsrWutwf = 1u << 2,
                           IcsrAlrWf = 3u,
                           CrAlrae = 1u << 8, CrAlraie = 1u << 12, SrAlraf = 1u, Msk1 = 1u << 7, Msk2 = 1u << 15, Msk3 = 1u << 23;
    }
}
