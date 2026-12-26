// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32F4 power controller (RM0383 chapter 5) with STANDBY for Renode. Renode's STM32_PWR keeps the
// registers but has no low-power modes: a STANDBY entry (PDDS + SLEEPDEEP + WFI) left the core in WFI, and
// the next SysTick woke it as from a plain sleep, so vr::sleep::deep() returned. renode.py loads this file
// with `include @Stm32F4Pwr.cs` and puts it in a copy of the platform:
//   pwr: Miscellaneous.SimoraStm32F4Pwr @ sysbus 0x40007000
// (STM32F1 has the same CR/CSR bits: the PWR of the F1 platform is this class with rtcIsr: -1.)
// With f7: true it is the F7's (RM0410 chapter 4): CR1, CSR1, CR2 and CSR2, WKUP1 = PA0 with a polarity, and the RTC wakes the chip from
// STANDBY only while CSR1.EIWUP is set. F7 and F446: the over-drive bits (ready at once) go off in STOP.
// with input 0 = WKUP pin (PA0) and input 1 = RTC wake-up (WakeupIRQ, also to EXTI 22).
//
// STANDBY: at WFI with CR.PDDS and SCB SCR.SLEEPDEEP set, the core is halted (nothing runs, interrupts
// included). A wake-up event (RTC wake-up timer, or a rising WKUP pin with CSR.EWUP) sets CSR.WUF and
// CSR.SBF and resets the machine, as the chip does: RAM and peripherals start again, the machine's reset
// macro reloads the program. What survives on the chip and is kept here: SBF, WUF, EWUP, and RTC ISR.WUTF
// after a timer wake-up (the RTC is in the backup domain; Renode's RTC model is reset with the machine, so
// reads of its ISR get WUTF ORed in until the firmware clears it). Not modelled: the RTC calendar and backup
// registers over STANDBY, the alarm/tamper/timestamp wake-ups, STOP's regulator bits (STOP itself works on
// WFI as in Renode), PVD.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.IRQControllers;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32F4Pwr : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        public SimoraStm32F4Pwr(IMachine machine, long rtcIsr = 0x0C, bool f7 = false)
        {
            this.machine = machine;
            this.rtcIsr = rtcIsr;
            this.f7 = f7;
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            foreach(var nvic in machine.GetPeripheralsOfType<NVIC>())   // Renode keeps SCR.SLEEPDEEP over a reset: the next WFI stopped the SysTick
            {
                nvic.DeepSleepEnabled = false;
            }
            cr = 0x0000C000;            // VOS: scale 1 (reset value on the F411)
            polarity = 0;
            if(!resetFromStandby)
            {
                csr = pins = 0;
                keepWutf = false;
            }
            resetFromStandby = false;
            standby = false;            // the hooks stay: the CPU and the RTC objects live through resets
        }

        public uint ReadDoubleWord(long offset)
        {
            Hook();
            switch(offset)
            {
            case 0x0: return cr;
            case 0x4: return csr | CsrVosRdy | (cr & OverDrive);   // the regulator is always ready, and so is the over-drive
            case 0x8: return polarity;
            case 0xC: return pins;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Hook();
            switch(offset)
            {
            case 0x0:
                if((value & CrCwuf) != 0 && !f7)
                {
                    csr &= ~CsrWuf;
                }
                if((value & CrCsbf) != 0)
                {
                    csr &= ~CsrSbf;
                }
                cr = value & ~(CrCwuf | CrCsbf);
                break;
            case 0x4:
                csr = (csr & ~(CsrEwup | CsrBre)) | (value & (CsrEwup | CsrBre));
                break;
            case 0x8:
                polarity = value & 0x3F00;
                pins &= ~(value & 0x3F);   // CWUPFx
                break;
            case 0xC:
                pins = (pins & 0x3F) | (value & 0x3F00);
                break;
            }
        }

        public void OnGPIO(int number, bool value)
        {
            var changed = value != inputs[number & 1];
            inputs[number & 1] = value;
            if(!standby || !changed || (number == 1 && !value))
            {
                return;
            }
            if(number == 0)
            {
                if(PinWakes(value)) { Wake(false); }
            }
            else if(!f7 || (csr & CsrEwup) != 0)   // the same bit is the F7's EIWUP
            {
                Wake(true);
            }
        }

        // The WFI hook and the RTC hooks are set when the firmware first touches PWR: by then the CPU and the
        // RTC exist. Once only: the same objects stay through machine resets.
        private void Hook()
        {
            if(hooked)
            {
                return;
            }
            hooked = true;
            foreach(var c in machine.SystemBus.GetCPUs())
            {
                if(c is TranslationCPU tc)
                {
                    cpu = tc;
                    tc.AddHookAtWfiStateChange(OnWfi);
                    break;
                }
            }
            if(rtcIsr >= 0 && machine.TryGetByName("sysbus.rtc", out IBusPeripheral rtc))
            {
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(rtc, (v, off) => off == rtcIsr && keepWutf ? v | RtcWutf : v);
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(rtc, (v, off) =>
                {
                    if(off == rtcIsr && (v & RtcWutf) == 0)
                    {
                        keepWutf = false;   // rc_w0: the firmware cleared the flag
                    }
                    return v;
                });
            }
        }

        private bool PinWakes(bool level) => f7 ? (pins & 0x100) != 0 && level == ((polarity & 0x100) == 0) : level && (csr & CsrEwup) != 0;

        private void OnWfi(bool inWfi)
        {
            if(!inWfi || standby || (cr & (CrPdds | OverDrive)) == 0)
            {
                return;
            }
            if((machine.SystemBus.ReadDoubleWord(ScbScr) & ScrSleepDeep) == 0)
            {
                return;
            }
            if((cr & CrPdds) == 0)
            {
                cr &= ~OverDrive;   // STOP
                return;
            }
            standby = true;
            this.Log(LogLevel.Info, "STANDBY entered");
            if(machine.TryGetByName("sysbus.powerTime", out IGPIOReceiver power))
            {
                power.OnGPIO(0, true);   // PowerTime.cs: the core is off until the reset
            }
            cpu.IsHalted = true;
            if((f7 ? (pins & 1) != 0 : (csr & CsrWuf) != 0) || PinWakes(inputs[0]))
            {
                Wake(false);   // a wake-up event already pending ends the STANDBY at once, as on the chip
            }
        }

        private void Wake(bool byTimer)
        {
            standby = false;
            csr |= CsrSbf | (f7 && !byTimer ? 0 : CsrWuf);
            if(f7 && !byTimer)
            {
                pins |= 1;
            }
            keepWutf = byTimer;
            resetFromStandby = true;
            this.Log(LogLevel.Info, "STANDBY left by {0}: reset", byTimer ? "the RTC wake-up timer" : "the WKUP pin");
            machine.RequestReset();
        }

        private readonly IMachine machine;
        private readonly bool[] inputs = new bool[2];
        private TranslationCPU cpu;
        private uint cr, csr, polarity, pins;   // the last two: the F7's CR2 and CSR2
        private readonly bool f7;
        private bool standby, hooked, keepWutf, resetFromStandby;

        private const uint CrPdds = 1u << 1, CrCwuf = 1u << 2, CrCsbf = 1u << 3;
        private const uint CsrWuf = 1u << 0, CsrSbf = 1u << 1, CsrEwup = 1u << 8, CsrBre = 1u << 9, CsrVosRdy = 1u << 14;
        private const uint OverDrive = 3u << 16;   // ODEN, ODSWEN; in the status register ODRDY, ODSWRDY
        private const ulong ScbScr = 0xE000ED10;
        private const uint ScrSleepDeep = 1u << 2;
        private readonly long rtcIsr;   // -1: the RTC keeps its flags over the reset itself (F1)
        private const uint RtcWutf = 1u << 10;
    }
}
