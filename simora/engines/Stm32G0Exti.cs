// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32G0 EXTI (RM0444 chapter 13) for Renode. Renode's stm32g0.repl places the F4 EXTI model
// there, whose registers do not match the G0 (its own comment says so): STM32Cube's HAL then sets edges in
// what the model takes for IMR, and no GPIO interrupt reaches the NVIC. renode.py loads this file with
// `include @Stm32G0Exti.cs` and puts it in the platform (generated, simora/stm32gen.py, or a copy of Renode's):
//   exti: IRQControllers.SimoraStm32G0Exti @ sysbus 0x40021800
// Inputs 0-33 are the direct lines (RTC, I2C wake-up, ...), as in the platform file. GPIO pins come in on
// their own inputs, 64 + 16 * port + pin (port A = 0), so each port has its own lines and EXTICR picks
// the port of each EXTI line as the chip does. Outputs 0-33 go to the NVIC as in the platform file.
// Lines 0-15: edge detection (RTSR1/FTSR1), pending in RPR1/FPR1 (write 1 to clear), software trigger
// (SWIER1), masked by IMR1. Lines 16-33: level, masked by IMR1/IMR2. Not modelled: events (EMR), PVD and
// COMP edge lines (16-18).
using System.Collections.Generic;
using System.Collections.ObjectModel;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.IRQControllers
{
    public class SimoraStm32G0Exti : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver, INumberedGPIOOutput
    {
        public SimoraStm32G0Exti(IMachine machine)
        {
            var c = new Dictionary<int, IGPIO>();
            for(var i = 0; i < Lines; i++)
            {
                c[i] = new GPIO();
            }
            Connections = new ReadOnlyDictionary<int, IGPIO>(c);
            Reset();
        }

        public IReadOnlyDictionary<int, IGPIO> Connections { get; }
        public long Size => 0x400;

        public void Reset()
        {
            rtsr = ftsr = rpr = fpr = 0;
            imr1 = 0xFFF80000;
            imr2 = 0x3;
            exticr = new uint[4];
            direct = 0;
            pins = new bool[6 * 16];
            Update();
        }

        public void OnGPIO(int number, bool value)
        {
            if(number >= GpioBase && number < GpioBase + pins.Length)
            {
                var i = number - GpioBase;
                var old = pins[i];
                pins[i] = value;
                var port = i / 16;
                var line = i % 16;
                if(old == value || Port(line) != port)
                {
                    return;
                }
                if(value && (rtsr & (1u << line)) != 0)
                {
                    rpr |= 1u << line;
                }
                if(!value && (ftsr & (1u << line)) != 0)
                {
                    fpr |= 1u << line;
                }
                Update();
                return;
            }
            if(number == 16)            // PVD output: the only edge line above the pins that is modelled
            {
                if(value && (rtsr & 1u << 16) != 0) { rpr |= 1u << 16; }
                if(!value && (ftsr & 1u << 16) != 0) { fpr |= 1u << 16; }
                Update();
                return;
            }
            if(number > 16 && number < Lines)
            {
                if(value)
                {
                    direct |= 1UL << number;
                }
                else
                {
                    direct &= ~(1UL << number);
                }
                Update();
                return;
            }
            this.Log(LogLevel.Warning, "EXTI input {0} not modelled", number);
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0x00: return rtsr;
                case 0x04: return ftsr;
                case 0x08: return 0;
                case 0x0C: return rpr;
                case 0x10: return fpr;
                case 0x60: case 0x64: case 0x68: case 0x6C: return exticr[(offset - 0x60) / 4];
                case 0x80: return imr1;
                case 0x90: return imr2;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0x00: rtsr = value & 0x3FFFF; break;
                case 0x04: ftsr = value & 0x3FFFF; break;
                case 0x08:
                    rpr |= value & 0x1FFFF;   // a software trigger shows as a rising edge (RM0444 13.5.3)
                    break;
                case 0x0C: rpr &= ~value; break;
                case 0x10: fpr &= ~value; break;
                case 0x60: case 0x64: case 0x68: case 0x6C: exticr[(offset - 0x60) / 4] = value; break;
                case 0x80: imr1 = value; break;
                case 0x90: imr2 = value; break;
                default: return;
            }
            Update();
        }

        private int Port(int line) => (int)((exticr[line / 4] >> (8 * (line % 4))) & 0xFF);

        private void Update()
        {
            ulong mask = imr1 | ((ulong)imr2 << 32);
            for(var i = 0; i < Lines; i++)
            {
                bool on;
                if(i <= 16)
                {
                    on = ((rpr | fpr) & (1u << i)) != 0;
                }
                else
                {
                    on = (direct & (1UL << i)) != 0;
                }
                Connections[i].Set(on && (mask & (1UL << i)) != 0);
            }
        }

        private const int Lines = 34;
        private const int GpioBase = 64;
        private uint rtsr, ftsr, rpr, fpr, imr1, imr2;
        private uint[] exticr;
        private ulong direct;
        private bool[] pins;
    }
}
