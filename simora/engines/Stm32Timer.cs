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
using System.Collections.Generic;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.GPIOPort;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;

namespace Antmicro.Renode.Peripherals.Timers
{
    public class SimoraStm32Timer : STM32_Timer, IGPIOReceiver, IDoubleWordPeripheral
    {
        public SimoraStm32Timer(IMachine machine, ulong frequency, uint initialLimit) : base(machine, frequency, initialLimit)
        {
            max = initialLimit;
            this.machine = machine;
            LimitReached += AskDma;
        }

        // DIER.CC1DE..CC4DE and UDE: one request a period, at the update. The chip asks for a CCR at the match, but the value counts from the next
        // update on (OCxPE, which ST's HAL sets for PWM and Renode does not model): written at the update the pin shows the same.
        private void AskDma()
        {
            var on = dier >> 8 & 0x1F;
            asks = 0;
            if (on == 0 || !Enabled)
            {
                return;
            }
            asks = (on & 1) << 15 | (on >> 1 & 0xF);   // UDE: any register; CCxDE: the CCR of the channel
            foreach (var name in new[] { "sysbus.dma1", "sysbus.dma2" })
            {
                if (machine.TryGetByName(name, out IGPIOReceiver dma))
                {
                    dma.OnGPIO(101, true);
                }
            }
            asks = 0;
        }

        public bool DmaAsks(bool toPeripheral, long offset)
        {
            var bit = IsCompare(offset) ? 1u << (int)(offset - 0x34) / 4 : 0;
            if (!toPeripheral || (asks & (bit | 1u << 15)) == 0)
            {
                return false;
            }
            asks &= ~((asks & bit) != 0 ? bit : 1u << 15);
            return true;
        }

        public void DmaLast()
        {
        }

        public new uint ReadDoubleWord(long offset)
        {
            return IsCompare(offset) && above[(offset - 0x34) / 4] is uint kept ? kept : base.ReadDoubleWord(offset) | (offset == 0x0C ? dier : 0);
        }

        public new void Reset()
        {
            Array.Clear(above, 0, above.Length);
            dier = 0;
            base.Reset();
        }

        public new void WriteDoubleWord(long offset, uint value)
        {
            if (offset == 0x0C)
            {
                dier = value & 0x5F00;   // the DMA enables, which the stock timer does not keep
            }
            if (IsCompare(offset))
            {
                WriteCompare(offset, value);
            }
            else
            {
                base.WriteDoubleWord(offset, value);
            }
            if (offset == 0x2C)   // ARR: a CCR may lie on its other side now
            {
                for (var at = 0x34; at <= 0x40; at += 4)
                {
                    WriteCompare(at, ReadDoubleWord(at));
                }
            }
            if (offset == 0x00 || offset == 0x08 || offset == 0x14)   // CR1, SMCR, EGR
            {
                ClockFollowsPins();
            }
            if (IsCompare(offset))
            {
                CompareNow((int)(offset - 0x34) / 4);
            }
        }

        private static bool IsCompare(long offset) => offset >= 0x34 && offset <= 0x40 && offset % 4 == 0;   // CCR1..4

        // A CCR above ARR never matches (a PWM duty of 100 %: ARR + 1). The stock timer runs a second counter to the match, and now and then
        // it got there just as the period ended: 40 us low every millisecond. So such a CCR goes to it as its largest value.
        private void WriteCompare(long offset, uint value)
        {
            var channel = (offset - 0x34) / 4;
            var output = (base.ReadDoubleWord(channel < 2 ? 0x18 : 0x1C) >> (int)(channel % 2 * 8) & 3) == 0;
            above[channel] = output && value > base.ReadDoubleWord(0x2C) ? value : (uint?)null;
            base.WriteDoubleWord(offset, above[channel] == null ? value : max);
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
            for (var channel = 0; channel < 2; channel++)   // a pin may have been handed to the timer since its last edge
            {
                if (HasPins(channel))
                {
                    level[channel] = PinLevel(channel);
                }
            }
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

        // From a pin: 1000 x (channel + 1) + 16 x port + pin (renode.py timer_pins). Of the pins that can carry a channel, the one in alternate
        // function mode does (MODER; the F1 has no such mode, there all of them count).
        public new void OnGPIO(int number, bool value)
        {
            if (number < 1000)
            {
                Input(number, value);
                return;
            }
            pins[number] = value;
            var channel = number / 1000 - 1;
            var input = (base.ReadDoubleWord(channel < 2 ? 0x18 : 0x1C) >> (channel % 2 * 8) & 3) != 0;
            if (input || (base.ReadDoubleWord(0x08) & 7) != 0)
            {
                Input(channel, PinLevel(channel));
            }
        }

        private bool HasPins(int channel) => pins.Keys.Any(n => n / 1000 - 1 == channel);

        private bool PinLevel(int channel) => pins.Any(p => p.Value && p.Key / 1000 - 1 == channel && Selected(p.Key % 1000));

        private bool Selected(int pin)
        {
            if (!ports.TryGetValue(pin / 16, out var port))
            {
                machine.TryGetByName("sysbus.gpioPort" + (char)('A' + pin / 16), out port);
                ports[pin / 16] = port;
            }
            return !(port is STM32_GPIOPort) || (((STM32_GPIOPort)port).ReadDoubleWord(0) >> (pin % 16 * 2) & 3) == 2;
        }

        private void Input(int number, bool value)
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
        private uint asks, dier;
        private readonly IMachine machine;
        private readonly Dictionary<int, bool> pins = new Dictionary<int, bool>();
        private readonly Dictionary<int, IPeripheral> ports = new Dictionary<int, IPeripheral>();
        private readonly uint max;   // of the counter: 16 or 32 bits
        private readonly uint?[] above = new uint?[4];
    }
}
