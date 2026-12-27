// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32 channel DMA (the "BDMA" block of STM32F1 RM0008 ch. 13, STM32G0 RM0444 ch. 10, STM32L4 RM0351
// ch. 11) for Renode. Renode's STM32G0DMA moves a whole block when a channel is enabled, ahead of the
// peripheral; as in Stm32F4Dma.cs a channel here moves an item only when its peripheral asks. The request is
// read from the registers of the peripheral CPAR points at, so DMAMUX (G0) and CSELR (L4) routing need no model
// (CSELR is kept as a plain register; DMAMUX is a register store in the platform):
//   SPI (bases in `spi`)          DR:  TX when CR2.TXDMAEN and SR.TXE, RX when CR2.RXDMAEN and SR.RXNE
//   USART v1/v2 (bases in `usart`) DR: TX when CR3.DMAT and SR.TXE, RX when CR3.DMAR and SR.RXNE
//   USART v3+ (bases in `usart3`) TDR / RDR: TX when CR3.DMAT and ISR.TXE, RX when CR3.DMAR and ISR.RXNE
//   ADC (`adc` F1: DR 0x4C, CR2.DMA and SR.EOC; `adc2` L4 and G0: DR 0x40, CFGR.DMAEN and ISR.EOC): RX
//   I2C DR, TXDR, RXDR and a timer's CCR1..4 and ARR: the peripheral says so itself (Stm32DmaAsk.cs)
// Other peripheral addresses and memory-to-memory move at once. Normal and circular mode, CNDTR counting down,
// PINC/MINC, PSIZE/MSIZE, HTIF/TCIF/GIF with their interrupts (outputs 0.. = channel 1..), IFCR, EN kept set at
// the end of a normal transfer (as on the chip). Channels are serviced when enabled and then every 50 us of
// virtual time while one is waiting. Not modelled: priorities, error flags.
using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Globalization;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.DMA
{
    public class SimoraStm32ChannelDma : IDoubleWordPeripheral, IKnownSize, INumberedGPIOOutput, IGPIOReceiver
    {
        public SimoraStm32ChannelDma(IMachine machine, int channels = 7, string spi = "", string usart = "", string usart3 = "", string adc = "", string adc2 = "")
        {
            this.machine = machine;
            count = Math.Max(1, Math.Min(8, channels));
            spiBases = Parse(spi);
            usartBases = Parse(usart);
            usart3Bases = Parse(usart3);
            adcBases = Parse(adc);
            adc2Bases = Parse(adc2);
            var c = new Dictionary<int, IGPIO>();
            chans = new Channel[count];
            for(var i = 0; i < count; i++)
            {
                c[i] = new GPIO();
                chans[i] = new Channel();
            }
            Connections = new ReadOnlyDictionary<int, IGPIO>(c);
            tick = new LimitTimer(machine.ClockSource, 1000000, this, "simora-dma", 50, Direction.Descending, false,
                                  WorkMode.Periodic, true, true);
            tick.LimitReached += Service;
        }

        public IReadOnlyDictionary<int, IGPIO> Connections { get; }
        public long Size => 0x400;

        public void OnGPIO(int number, bool value)
        {
            // Request lines of Renode's own peripherals (SPI DMAReceive) are not used: requests are read from the peripherals' registers.
            // Simora's ADC tells of each triggered conversion, or a stream above 20 kHz loses samples between two looks (50 us apart).
            if((number == AdcRequest || number == TimerRequest) && value)
            {
                Service();
            }
        }

        private const int AdcRequest = 100, TimerRequest = 101;

        // From renode.py, at the start and after a woken snapshot: hooks are not in it
        public void Watch()
        {
            SimoraDmaAsk.KeepDmat(machine, usartBases);
            SimoraDmaAsk.PackSpi(machine, spiBases);
        }

        public void Reset()
        {
            for(var i = 0; i < count; i++)
            {
                chans[i] = new Channel();
                Connections[i].Unset();
            }
            cselr = 0;
            tick.Enabled = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0x00)
            {
                uint r = 0;
                for(var i = 0; i < count; i++)
                {
                    var f = chans[i].Flags;
                    r |= (f | (f != 0 ? GIF : 0)) << (4 * i);
                }
                return r;
            }
            if(offset == 0xA8)
            {
                return cselr;
            }
            var ch = At(offset, out var reg);
            if(ch == null)
            {
                return 0;
            }
            switch(reg)
            {
                case 0x0: return ch.Ccr;
                case 0x4: return ch.Cndtr;
                case 0x8: return ch.Cpar;
                case 0xC: return ch.Cmar;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x04)   // IFCR: CGIF clears all flags of the channel
            {
                for(var i = 0; i < count; i++)
                {
                    var v = (value >> (4 * i)) & 0xF;
                    chans[i].Flags &= (v & GIF) != 0 ? 0 : ~v;
                }
                UpdateIrqs();
                return;
            }
            if(offset == 0xA8)
            {
                cselr = value;
                return;
            }
            var ch = At(offset, out var reg);
            if(ch == null)
            {
                return;
            }
            var enabled = (ch.Ccr & EN) != 0;
            switch(reg)
            {
                case 0x0:
                    ch.Ccr = value & 0x7FFF;
                    if((value & EN) != 0 && !enabled)
                    {
                        ch.Total = ch.Cndtr;
                        ch.Mem = ch.Cmar;
                        ch.Per = ch.Cpar;
                        ch.Done = 0;
                        Service();
                    }
                    break;
                case 0x4: if(!enabled) { ch.Cndtr = value & 0xFFFF; } break;
                case 0x8: if(!enabled) { ch.Cpar = value; } break;
                case 0xC: if(!enabled) { ch.Cmar = value; } break;
            }
            UpdateIrqs();
        }

        private Channel At(long offset, out long reg)
        {
            reg = 0;
            if(offset < 0x08 || offset >= 0x08 + 0x14 * count)
            {
                return null;
            }
            reg = (offset - 0x08) % 0x14;
            return reg <= 0xC ? chans[(offset - 0x08) / 0x14] : null;
        }

        private void Service()
        {
            var bus = machine.SystemBus;
            var progress = true;
            var moved = 0;
            while(progress && moved < 200000)   // round robin, one item per channel per round (SPI TX then RX)
            {
                progress = false;
                foreach(var ch in chans)
                {
                    if((ch.Ccr & EN) == 0 || ch.Cndtr == 0)
                    {
                        continue;
                    }
                    var toPeripheral = (ch.Ccr & DIR) != 0;
                    var ready = (ch.Ccr & MEM2MEM) != 0 ? null : Request(bus, ch.Cpar, toPeripheral);
                    if(ready == null)
                    {
                        while((ch.Ccr & EN) != 0 && ch.Cndtr != 0) { Move(bus, ch, toPeripheral); moved++; }
                        progress = true;
                    }
                    else if(ready == true)
                    {
                        Move(bus, ch, toPeripheral);
                        moved++;
                        progress = true;
                    }
                }
            }
            var waiting = false;
            foreach(var ch in chans)
            {
                waiting |= (ch.Ccr & EN) != 0 && ch.Cndtr != 0;
            }
            tick.Enabled = waiting;
            UpdateIrqs();
        }

        // true / false: the peripheral asks or not; null: not a peripheral this model knows (moves at once).
        private bool? Request(IBusController bus, uint par, bool toPeripheral)
        {
            if(SimoraDmaAsk.Asks(machine, par, toPeripheral) is bool asks)   // I2C, timers
            {
                return asks;
            }
            foreach(var b in spiBases)
            {
                if(par == b + 0x0C)
                {
                    var cr2 = bus.ReadDoubleWord(b + 0x04);
                    var sr = bus.ReadDoubleWord(b + 0x08);
                    return toPeripheral ? (cr2 & 2) != 0 && (sr & 2) != 0 : (cr2 & 1) != 0 && (sr & 1) != 0;
                }
            }
            foreach(var b in usartBases)
            {
                if(par == b + 0x04)
                {
                    var cr3 = bus.ReadDoubleWord(b + 0x14);
                    var sr = bus.ReadDoubleWord(b + 0x00);
                    return toPeripheral ? (cr3 & 0x80) != 0 && (sr & 0x80) != 0 : (cr3 & 0x40) != 0 && (sr & 0x20) != 0;
                }
            }
            foreach(var b in usart3Bases)
            {
                if(par == b + (toPeripheral ? 0x28u : 0x24u))
                {
                    var cr3 = bus.ReadDoubleWord(b + 0x08);
                    var isr = bus.ReadDoubleWord(b + 0x1C);
                    return toPeripheral ? (cr3 & 0x80) != 0 && (isr & 0x80) != 0 : (cr3 & 0x40) != 0 && (isr & 0x20) != 0;
                }
            }
            foreach(var b in adcBases)   // STM32F1 ADC: DR at 0x4C, CR2.DMA (bit 8) and SR.EOC (bit 1)
            {
                if(par == b + 0x4C && !toPeripheral)
                {
                    return (bus.ReadDoubleWord(b + 0x08) & 0x100) != 0 && (bus.ReadDoubleWord(b) & 2) != 0;
                }
            }
            foreach(var b in adc2Bases)   // STM32L4 and G0 ADC: DR at 0x40, CFGR.DMAEN (bit 0) and ISR.EOC (bit 2)
            {
                if(par == b + 0x40 && !toPeripheral)
                {
                    return (bus.ReadDoubleWord(b + 0x0C) & 1) != 0 && (bus.ReadDoubleWord(b) & 4) != 0;
                }
            }
            return null;
        }

        private void Move(IBusController bus, Channel ch, bool toPeripheral)
        {
            if(ch.Cndtr == 1 && (ch.Ccr & (CIRC | MEM2MEM)) == 0)
            {
                SimoraDmaAsk.Last(machine, ch.Per);
            }
            var psize = 1 << (int)((ch.Ccr >> 8) & 3);
            var msize = 1 << (int)((ch.Ccr >> 10) & 3);
            ulong src = toPeripheral ? ch.Mem : ch.Per;
            ulong dst = toPeripheral ? ch.Per : ch.Mem;
            var ssize = toPeripheral ? msize : psize;
            var dsize = toPeripheral ? psize : msize;
            uint v = ssize == 1 ? bus.ReadByte(src) : ssize == 2 ? bus.ReadWord(src) : bus.ReadDoubleWord(src);
            if(dsize == 1) { bus.WriteByte(dst, (byte)v); }
            else if(dsize == 2) { bus.WriteWord(dst, (ushort)v); }
            else { bus.WriteDoubleWord(dst, v); }
            if((ch.Ccr & PINC) != 0) { ch.Per += (uint)psize; }
            if((ch.Ccr & MINC) != 0) { ch.Mem += (uint)msize; }
            ch.Cndtr--;
            ch.Done++;
            if(ch.Done * 2 == ch.Total)
            {
                ch.Flags |= HTIF;
            }
            if(ch.Cndtr == 0)
            {
                ch.Flags |= TCIF;
                if((ch.Ccr & CIRC) != 0)
                {
                    ch.Cndtr = ch.Total;
                    ch.Mem = ch.Cmar;
                    ch.Per = ch.Cpar;
                    ch.Done = 0;
                }
            }
        }

        private void UpdateIrqs()
        {
            for(var i = 0; i < count; i++)
            {
                var ch = chans[i];
                var on = ((ch.Ccr & TCIE) != 0 && (ch.Flags & TCIF) != 0) || ((ch.Ccr & HTIE) != 0 && (ch.Flags & HTIF) != 0);
                Connections[i].Set(on);
            }
        }

        private static uint[] Parse(string list)
        {
            return (list ?? "").Split(new[] { ' ', ',' }, StringSplitOptions.RemoveEmptyEntries)
                .Select(s => uint.Parse(s.StartsWith("0x") ? s.Substring(2) : s, NumberStyles.HexNumber)).ToArray();
        }

        private class Channel
        {
            public uint Ccr, Cndtr, Cpar, Cmar, Flags, Total, Mem, Per, Done;
        }

        private const uint EN = 1, TCIE = 2, HTIE = 4, DIR = 1u << 4, CIRC = 1u << 5, PINC = 1u << 6, MINC = 1u << 7,
                           MEM2MEM = 1u << 14, GIF = 1, TCIF = 2, HTIF = 4;
        private readonly IMachine machine;
        private readonly int count;
        private readonly Channel[] chans;
        private readonly uint[] spiBases, usartBases, usart3Bases, adcBases, adc2Bases;
        private readonly LimitTimer tick;
        private uint cselr;
    }
}
