// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32 general-purpose timer for Renode with the slave modes the stock STM32_Timer leaves out. A thin
// subclass: every register and every other mode is the stock timer's. Loaded with `include @Stm32Timer.cs`
// and used in place of Timers.STM32_Timer (same constructor properties):
//   timer2: Timers.SimoraStm32Timer @ sysbus 0x40000000
//       frequency: 10000000
//       initialLimit: 0xFFFFFFFF
// While CEN is set, the channel 1 and 2 pins (TI1, TI2) drive the counter:
//   * encoder modes SMS = 1, 2, 3 (RM0383 table 52): counts on TI1 edges, TI2 edges or both, direction from the
//     other input, polarity from CC1P / CC2P; the counter wraps at ARR (0 .. ARR).
//   * external clock mode 1, SMS = 7, TS = 4 (TI1F_ED, both edges of TI1), 5 (TI1FP1) or 6 (TI2FP2): one count per
//     selected edge, rising unless the channel's CCxP is set.
// Not modelled: the input filters (ICxF), the prescaler of the input (ICxPSC), ETR (external clock mode 2),
// gated, reset and trigger modes, the update event and its interrupt on the wrap of an externally counted timer,
// and the counter direction bit. A wrap simply restarts the count at zero.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraStm32Timer : STM32_Timer, IGPIOReceiver, IDoubleWordPeripheral
    {
        public SimoraStm32Timer(IMachine machine, ulong frequency, uint initialLimit) : base(machine, frequency, initialLimit)
        {
        }

        public new uint ReadDoubleWord(long offset)
        {
            return base.ReadDoubleWord(offset);
        }

        public new void WriteDoubleWord(long offset, uint value)
        {
            base.WriteDoubleWord(offset, value);
            if (offset == 0x00 || offset == 0x08 || offset == 0x14)   // CR1, SMCR, EGR
            {
                ClockFollowsPins();
            }
            if (offset >= 0x34 && offset <= 0x40 && offset % 4 == 0)   // CCR1..4
            {
                CompareNow((int)(offset - 0x34) / 4);
            }
        }

        // In the PWM modes the output follows CNT < CCR. The stock timer changes it at the match and at the update only, so a CCR written
        // below the counter while the output is active left it active: for the rest of the period, and for good with a CCR of 0.
        // The compare preload (OCxPE: the new CCR counts from the next update on) is not modelled.
        private void CompareNow(int channel)
        {
            var ccmr = base.ReadDoubleWord(channel < 2 ? 0x18 : 0x1C) >> (channel % 2 * 8);
            var mode = (ccmr >> 4) & 7;
            var on = (base.ReadDoubleWord(0x20) >> (4 * channel) & 1) != 0;
            if (on && (ccmr & 3) == 0 && (mode == 6 || mode == 7) && base.ReadDoubleWord(0x24) >= base.ReadDoubleWord(0x34 + 4 * channel))
            {
                Connections[channel].Set(mode == 7);
            }
        }

        // With a slave mode that counts the pins the internal clock stops; otherwise it runs as CEN says.
        private void ClockFollowsPins()
        {
            var cen = (base.ReadDoubleWord(0x00) & 1) != 0;
            var sms = base.ReadDoubleWord(0x08) & 7;
            var external = (sms >= 1 && sms <= 3) || sms == 7;
            if (cen && external)
            {
                Enabled = false;
            }
            else if (cen && !Enabled)
            {
                Enabled = true;
            }
        }

        public new void OnGPIO(int number, bool value)
        {
            if (number < 0 || number > 1)
            {
                base.OnGPIO(number, value);
                return;
            }
            var previous = level[number];
            level[number] = value;
            if (previous == value)
            {
                base.OnGPIO(number, value);
                return;
            }
            var cr1 = base.ReadDoubleWord(0x00);
            var smcr = base.ReadDoubleWord(0x08);
            var ccer = base.ReadDoubleWord(0x20);
            var sms = smcr & 7;
            var enabled = (cr1 & 1) != 0;
            if (!enabled)
            {
                base.OnGPIO(number, value);
                return;
            }
            var inverted1 = (ccer & 0x2) != 0;    // CC1P
            var inverted2 = (ccer & 0x20) != 0;   // CC2P
            var ti1 = level[0] ^ inverted1;
            var ti2 = level[1] ^ inverted2;
            var rising = value ^ (number == 0 ? inverted1 : inverted2);   // an edge of the (polarity-corrected) input
            if (sms >= 1 && sms <= 3)
            {
                var onTi1 = number == 0 && sms != 2;
                var onTi2 = number == 1 && sms != 1;
                if (!onTi1 && !onTi2)
                {
                    return;
                }
                // The other input's level decides the direction: TI1 rising with TI2 low, TI1 falling with TI2 high,
                // TI2 rising with TI1 high and TI2 falling with TI1 low all count up.
                bool up;
                if (number == 0)
                {
                    up = rising ? !ti2 : ti2;
                }
                else
                {
                    up = rising ? ti1 : !ti1;
                }
                Step(up);
                return;
            }
            if (sms == 7)
            {
                var ts = (smcr >> 4) & 7;
                var count = false;
                if (ts == 4 && number == 0)
                {
                    count = true;                         // TI1F_ED: both edges
                }
                else if (ts == 5 && number == 0)
                {
                    count = rising;                       // TI1FP1
                }
                else if (ts == 6 && number == 1)
                {
                    count = rising;                       // TI2FP2
                }
                if (count)
                {
                    Step(true);
                }
                return;
            }
            base.OnGPIO(number, value);
        }

        private void Step(bool up)
        {
            var arr = base.ReadDoubleWord(0x2C);
            var limit = (ulong)arr;
            var value = Value;
            if (up)
            {
                value = value >= limit ? 0 : value + 1;
            }
            else
            {
                value = value == 0 ? limit : value - 1;
            }
            Value = value;
        }

        private readonly bool[] level = new bool[2];
    }
}
