// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32H742/743/750/753 power controller (PWR, RM0433 chapter 6) with STANDBY for Renode, whose STM32H7 platform answers this
// address with fixed values. renode.py puts it in the platform copy:
//   pwr: Miscellaneous.SimoraStm32H7Pwr @ sysbus 0x58024800
// with input 0 = WKUP1 (PA0) and input 1 = the RTC wake-up timer (WakeupIRQ, also to EXTI 19).
//
// Registers keep what is written; the supply and the voltage scale are ready at once (CSR1.ACTVOS follows D3CR.VOS). At WFI with
// SCB SCR.SLEEPDEEP and CPUCR.PDDS_D1, PDDS_D2 and PDDS_D3 set the core is halted (STANDBY). The RTC wake-up timer, or WKUP1 at the level
// that WKUPEPR asks for, sets CPUCR.SBF (and WKUPFR) and resets the machine, as the chip does. RTC ISR.WUTF outlives that reset here, as in
// Stm32F4Pwr.cs. Not modelled: domains in STANDBY one by one, the other five WKUP pins, the RTC calendar and backup registers over
// STANDBY, PVD, what STOP does to the clocks (STOP itself works on WFI as in Renode).
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.IRQControllers;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32H7Pwr : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        public SimoraStm32H7Pwr(IMachine machine)
        {
            this.machine = machine;
            Reset();
        }

        public long Size => 0x400;

        public void Reset()
        {
            foreach(var nvic in machine.GetPeripheralsOfType<NVIC>())   // see Stm32F4Pwr.cs
            {
                nvic.DeepSleepEnabled = false;
            }
            cr1 = 0xF000C000;
            cr2 = 0;
            cr3 = 0x00000006;           // LDOEN, SCUEN
            d3cr = 0x4000;              // VOS: scale 3
            if(!resetFromStandby)
            {
                cpucr = wkupfr = wkupepr = 0;
                keepWutf = false;
            }
            cpucr &= Flags;
            resetFromStandby = false;
            standby = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            Hook();
            switch(offset)
            {
            case 0x00: return cr1;
            case 0x04: return ActVosRdy | (d3cr & Vos);
            case 0x08: return cr2 | (cr2 & 1) << 16;               // BRRDY = BREN
            case 0x0C: return cr3 | (cr3 & 1u << 24) << 2 | 1u << 26;   // USB33RDY: the board feeds VDD33USB
            case 0x10: return cpucr;
            case 0x18: return d3cr | ActVosRdy;                    // VOSRDY is the same bit
            case 0x24: return wkupfr;
            case 0x28: return wkupepr;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Hook();
            switch(offset)
            {
            case 0x00: cr1 = value | 0xF0000000; break;
            case 0x08: cr2 = value & 0x11; break;
            case 0x0C: cr3 = value & 0x03000307; break;
            case 0x10:
                cpucr = (cpucr & Flags) | (value & ~(Flags | Cssf));
                if((value & Cssf) != 0) { cpucr &= ~Flags; }
                break;
            case 0x18: d3cr = value & Vos; break;
            case 0x20: wkupfr &= ~(value & 0x3F); break;
            case 0x28: wkupepr = value & 0x0FFF3F3F; break;
            }
        }

        public void OnGPIO(int number, bool value)
        {
            var changed = value != inputs[number & 1];
            inputs[number & 1] = value;
            if(!standby || !changed)
            {
                return;
            }
            if(number == 1 ? value : PinWakes(value))
            {
                Wake(number == 1);
            }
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
            if(machine.TryGetByName("sysbus.rtc", out IBusPeripheral rtc))
            {
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(rtc, (v, off) => off == RtcIsr && keepWutf ? v | RtcWutf : v);
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(rtc, (v, off) =>
                {
                    if(off == RtcIsr && (v & RtcWutf) == 0)
                    {
                        keepWutf = false;   // rc_w0: the firmware cleared the flag
                    }
                    return v;
                });
            }
        }

        private bool PinWakes(bool level) => (wkupepr & 1) != 0 && level == ((wkupepr & 0x100) == 0);

        private void OnWfi(bool inWfi)
        {
            if(!inWfi || standby || (cpucr & Pdds) != Pdds || (machine.SystemBus.ReadDoubleWord(ScbScr) & ScrSleepDeep) == 0)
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
            if((wkupfr & wkupepr & 1) != 0 || PinWakes(inputs[0]))
            {
                Wake(false);   // a wake-up event already pending ends the STANDBY at once, as on the chip
            }
        }

        private void Wake(bool byTimer)
        {
            standby = false;
            cpucr |= Sbf;
            if(!byTimer)
            {
                wkupfr |= 1;
            }
            keepWutf = byTimer;
            resetFromStandby = true;
            this.Log(LogLevel.Info, "STANDBY left by {0}: reset", byTimer ? "the RTC wake-up timer" : "the WKUP pin");
            machine.RequestReset();
        }

        private readonly IMachine machine;
        private readonly bool[] inputs = new bool[2];
        private TranslationCPU cpu;
        private uint cr1, cr2, cr3, cpucr, d3cr, wkupfr, wkupepr;
        private bool standby, hooked, keepWutf, resetFromStandby;

        private const uint ActVosRdy = 1u << 13, Vos = 3u << 14;
        private const uint Pdds = 7, Cssf = 1u << 9, Sbf = 7u << 6, Flags = 0xFu << 5;   // STOPF, SBF, SBF_D1, SBF_D2
        private const ulong ScbScr = 0xE000ED10;
        private const uint ScrSleepDeep = 1u << 2;
        private const long RtcIsr = 0x0C;
        private const uint RtcWutf = 1u << 10;
    }
}
