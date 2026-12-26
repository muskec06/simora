// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32L4, STM32G0 and STM32G4 power controller (RM0351, RM0444, RM0440: the same CR1..SCR layout) with
// STANDBY for Renode. The L4 platform had PWR as plain memory and G0 none: a STANDBY entry (CR1.LPMS = 011 + SLEEPDEEP + WFI) left the core in WFI, and the next SysTick woke
// it as from a plain sleep, so vr::sleep::deep() returned. STOP works on WFI as in Renode (clocks are not modelled). renode.py loads this file
// with `include @Stm32LpPwr.cs` and puts it in a copy of the platform:
//   pwr: Miscellaneous.SimoraStm32LpPwr @ sysbus 0x40007000
//       rtcIsr: 0x0C   (L4: the F4 RTC's ISR, whose WUTF is kept over STANDBY here; G0, G4: -1, their RTC model keeps its own)
// with input 0 = WKUP1 pin (PA0) and input 1 = RTC wake-up (L4: WakeupIRQ, also to EXTI 20; G0: IRQ).
//
// STANDBY: at WFI with CR1.LPMS = 011 and SCB SCR.SLEEPDEEP set, the core is halted (nothing runs, interrupts
// included). A wake-up event (RTC wake-up timer, or an edge on WKUP1 with CR3.EWUP1, the polarity in CR4.WP1)
// sets SR1.WUF1 or WUFI and SR1.SBF and resets the machine, as the chip does: RAM and peripherals start again, the machine's reset
// macro reloads the program. What survives on the chip and is kept here: SBF, WUF1, WUFI, CR3, CR4, and RTC ISR.WUTF
// after a timer wake-up (the RTC is in the backup domain; Renode's RTC model is reset with the machine, so
// reads of its ISR get WUTF ORed in until the firmware clears it). Not modelled: the RTC calendar and backup
// registers over STANDBY, the alarm/tamper/timestamp wake-ups, WKUP2..5, SHUTDOWN, STOP0/1/2 differences, PVD, PUCR/PDCR.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.IRQControllers;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32LpPwr : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        public SimoraStm32LpPwr(IMachine machine, long rtcIsr = 0x0C)
        {
            this.machine = machine;
            this.rtcIsr = rtcIsr;
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            foreach(var nvic in machine.GetPeripheralsOfType<NVIC>())   // Renode keeps SCR.SLEEPDEEP over a reset: the next WFI stopped the SysTick
            {
                nvic.DeepSleepEnabled = false;
            }
            if(!resetFromStandby)
            {
                cr3 = 0;
                cr4 = 0;
                sr1 = 0;
                keepWutf = false;
            }
            regs = new uint[0x100];
            regs[0] = 0x00000200;       // CR1: VOS range 1
            resetFromStandby = false;
            standby = false;            // the hooks stay: the CPU and the RTC objects live through resets
        }

        public uint ReadDoubleWord(long offset)
        {
            Hook();
            switch(offset)
            {
            case 0x08: return cr3;
            case 0x0C: return cr4;
            case 0x10: return sr1;
            case 0x14: return 0;        // SR2: the regulator is always ready (VOSF 0), no PVD flags
            case 0x18: return 0;
            default: return offset >= 0 && offset < 0x400 ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Hook();
            switch(offset)
            {
            case 0x08:
                cr3 = value & Cr3Mask;
                break;
            case 0x0C:
                cr4 = value & 0x1F;
                break;
            case 0x18:                  // SCR: write 1 clears
                sr1 &= ~(value & (CwufAll | CsbfBit));
                break;
            case 0x10:
            case 0x14:
                break;
            default:
                if(offset >= 0 && offset < 0x400)
                {
                    regs[offset / 4] = value;
                }
                break;
            }
        }

        public void OnGPIO(int number, bool value)
        {
            var previous = inputs[number & 1];
            inputs[number & 1] = value;
            if(!standby || value == previous)
            {
                return;
            }
            if(number == 0 && (cr3 & Ewup1) != 0 && PinActive())
            {
                Wake(false);
            }
            else if(number == 1 && value)
            {
                Wake(true);
            }
        }

        private bool PinActive()
        {
            return inputs[0] != ((cr4 & Wp1) != 0);   // WP1 = 0: high is the wake-up level; 1: low
        }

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

        private void OnWfi(bool inWfi)
        {
            if(!inWfi || standby || (regs[0] & CrLpmsMask) != CrLpmsStandby)
            {
                return;
            }
            if((machine.SystemBus.ReadDoubleWord(ScbScr) & ScrSleepDeep) == 0)
            {
                return;
            }
            standby = true;
            this.Log(LogLevel.Info, "STANDBY entered");
            if(machine.TryGetByName("sysbus.powerTime", out IGPIOReceiver power))
            {
                power.OnGPIO(0, true);   // PowerTime.cs: the core is off until the reset
            }
            cpu.IsHalted = true;
            if((sr1 & Wuf1) != 0 || ((cr3 & Ewup1) != 0 && PinActive()))
            {
                Wake(false);   // a wake-up event already pending ends the STANDBY at once, as on the chip
            }
        }

        private void Wake(bool byTimer)
        {
            standby = false;
            sr1 |= (byTimer ? Wufi : Wuf1) | SbfBit;
            keepWutf = byTimer;
            resetFromStandby = true;
            this.Log(LogLevel.Info, "STANDBY left by {0}: reset", byTimer ? "the RTC wake-up timer" : "the WKUP1 pin");
            machine.RequestReset();
        }

        private readonly IMachine machine;
        private readonly long rtcIsr;
        private readonly bool[] inputs = new bool[2];
        private TranslationCPU cpu;
        private uint[] regs = new uint[0x100];
        private uint cr3, cr4, sr1;
        private bool standby, hooked, keepWutf, resetFromStandby;

        private const uint CrLpmsMask = 7, CrLpmsStandby = 3;
        private const uint Ewup1 = 1, Wp1 = 1, Cr3Mask = 0x1F | (1u << 15) | (1u << 10) | (1u << 8);
        private const uint Wuf1 = 1, CwufAll = 0x1F, SbfBit = 1u << 8, CsbfBit = 1u << 8, Wufi = 1u << 15;
        private const ulong ScbScr = 0xE000ED10;
        private const uint ScrSleepDeep = 1u << 2;
        private const uint RtcWutf = 1u << 10;
    }
}
