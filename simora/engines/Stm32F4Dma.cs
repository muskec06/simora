// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: STM32F4 DMA1/DMA2 (RM0383 chapter 9) for Renode, in place of Renode's STM32DMA, which moves a
// memory-to-peripheral block at once when the stream is enabled and so runs ahead of the peripheral (Verino's
// SPI DMA lost its received bytes, its UART receive ring never filled). Here a stream moves an item only when
// its peripheral asks, as on the chip: the request is read from the peripheral's own registers through the
// system bus, for the peripheral PAR points at:
//   SPI1..5  DR: TX when CR2.TXDMAEN and SR.TXE, RX when CR2.RXDMAEN and SR.RXNE
//   USART1/2/3/6 DR: TX when CR3.DMAT and SR.TXE, RX when CR3.DMAR and SR.RXNE
//   USART1/2/3/6, UART4/5/7/8 of the STM32F7 TDR / RDR: TX when CR3.DMAT and ISR.TXE, RX when CR3.DMAR and ISR.RXNE
//   SPI1..5 of the STM32H7 TXDR / RXDR: TX when CFG1.TXDMAEN and SR.TXP, RX when CFG1.RXDMAEN and SR.RXP; its DMAMUX only routes, so it is not asked
//   ADC1 DR: when CR2.DMA and SR.EOC
//   I2C DR, TXDR, RXDR and a timer's CCR1..4 and ARR: the peripheral says so itself (Stm32DmaAsk.cs)
// Other peripherals (memory-to-peripheral) move at once, memory-to-memory moves at once. Normal and circular
// mode, NDTR counting down, PINC/MINC, PSIZE/MSIZE, HTIF/TCIF with their interrupts, LIFCR/HIFCR, EN cleared at
// the end of a normal transfer. Streams are serviced when enabled and then every 50 us of virtual time while
// one is waiting. Not modelled: FIFO mode (moves as direct mode), double buffer, priorities, error flags.
using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.DMA
{
    public class SimoraStm32F4Dma : IDoubleWordPeripheral, IKnownSize, INumberedGPIOOutput, IGPIOReceiver
    {
        public SimoraStm32F4Dma(IMachine machine)
        {
            this.machine = machine;
            var c = new Dictionary<int, IGPIO>();
            for(var i = 0; i < 8; i++)
            {
                c[i] = new GPIO();
                streams[i] = new Stream();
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
            SimoraDmaAsk.KeepDmat(machine, UsartBases);
            SimoraDmaAsk.PackSpi(machine, SpiBases);
        }

        public void Reset()
        {
            for(var i = 0; i < 8; i++)
            {
                streams[i] = new Stream();
                Connections[i].Unset();
            }
            tick.Enabled = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0x00 || offset == 0x04)
            {
                uint r = 0;
                for(var k = 0; k < 4; k++)
                {
                    var s = streams[(offset == 0x00 ? 0 : 4) + k];
                    r |= s.Flags << Shift[k];
                }
                return r;
            }
            if(offset >= 0x10 && offset < 0x10 + 8 * 0x18)
            {
                var s = streams[(offset - 0x10) / 0x18];
                switch((offset - 0x10) % 0x18)
                {
                    case 0x00: return s.Cr;
                    case 0x04: return s.Ndtr;
                    case 0x08: return s.Par;
                    case 0x0C: return s.M0ar;
                    case 0x10: return s.M1ar;
                    case 0x14: return s.Fcr | 0x20;   // FS: FIFO empty
                }
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x08 || offset == 0x0C)
            {
                for(var k = 0; k < 4; k++)
                {
                    var s = streams[(offset == 0x08 ? 0 : 4) + k];
                    s.Flags &= ~((value >> Shift[k]) & 0x3D);
                }
                UpdateIrqs();
                return;
            }
            if(offset < 0x10 || offset >= 0x10 + 8 * 0x18)
            {
                return;
            }
            var st = streams[(offset - 0x10) / 0x18];
            var enabled = (st.Cr & EN) != 0;
            switch((offset - 0x10) % 0x18)
            {
                case 0x00:
                    var wasOn = enabled;
                    st.Cr = value;
                    if((value & EN) != 0 && !wasOn)
                    {
                        st.Total = st.Ndtr;
                        st.Mem = st.M0ar;
                        st.Per = st.Par;
                        st.Done = 0;
                        Service();
                    }
                    break;
                case 0x04: if(!enabled) { st.Ndtr = value & 0xFFFF; } break;
                case 0x08: if(!enabled) { st.Par = value; } break;
                case 0x0C: if(!enabled) { st.M0ar = value; } break;
                case 0x10: st.M1ar = value; break;
                case 0x14: st.Fcr = value; break;
            }
            UpdateIrqs();
        }

        private void Service()
        {
            var bus = machine.SystemBus;
            var progress = true;
            var moved = 0;
            while(progress && moved < 200000)   // round robin, one item per stream per round (SPI TX then RX)
            {
                progress = false;
                foreach(var s in streams)
                {
                    if((s.Cr & EN) == 0 || s.Ndtr == 0)
                    {
                        continue;
                    }
                    var dir = (s.Cr >> 6) & 3;
                    var ready = dir == 2 ? null : Request(bus, s.Par, dir == 1);   // asked once: a timer's yes is good for one item
                    if(dir == 2 || (dir == 1 && ready == null))
                    {
                        while((s.Cr & EN) != 0 && s.Ndtr != 0) { Move(bus, s, dir); moved++; }
                        progress = true;
                        continue;
                    }
                    if(ready == true)
                    {
                        Move(bus, s, dir);
                        moved++;
                        progress = true;
                    }
                }
            }
            var waiting = false;
            foreach(var s in streams)
            {
                waiting |= (s.Cr & EN) != 0 && s.Ndtr != 0;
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
            foreach(var b in SpiBases)
            {
                if(par == b + 0x20 || par == b + 0x30)   // H7: TXDR, RXDR; CFG1.TXDMAEN and SR.TXP, CFG1.RXDMAEN and SR.RXP
                {
                    var cfg1 = bus.ReadDoubleWord(b + 0x08);
                    var h7sr = bus.ReadDoubleWord(b + 0x14);
                    return toPeripheral ? (cfg1 & 1u << 15) != 0 && (h7sr & 2) != 0 : (cfg1 & 1u << 14) != 0 && (h7sr & 1) != 0;
                }
                if(par == b + 0x0C)
                {
                    var cr2 = bus.ReadDoubleWord(b + 0x04);
                    var sr = bus.ReadDoubleWord(b + 0x08);
                    return toPeripheral ? (cr2 & 2) != 0 && (sr & 2) != 0 : (cr2 & 1) != 0 && (sr & 1) != 0;
                }
            }
            foreach(var b in UsartBases)
            {
                if(par == b + 0x04)
                {
                    var cr3 = bus.ReadDoubleWord(b + 0x14);
                    var sr = bus.ReadDoubleWord(b + 0x00);
                    return toPeripheral ? (cr3 & 0x80) != 0 && (sr & 0x80) != 0 : (cr3 & 0x40) != 0 && (sr & 0x20) != 0;
                }
            }
            foreach(var b in F7UsartBases)
            {
                if(par == b + 0x24 || par == b + 0x28)
                {
                    var cr3 = bus.ReadDoubleWord(b + 0x08);
                    var isr = bus.ReadDoubleWord(b + 0x1C);
                    return toPeripheral ? (cr3 & 0x80) != 0 && (isr & 0x80) != 0 : (cr3 & 0x40) != 0 && (isr & 0x20) != 0;
                }
            }
            if(par == 0x40022040)   // H7: ADC1 DR, CFGR.DMNGT one-shot or circular, ISR.EOC
            {
                return !toPeripheral && (bus.ReadDoubleWord(0x4002200C) & 1) != 0 && (bus.ReadDoubleWord(0x40022000) & 4) != 0;
            }
            if(par == 0x4001204C)   // ADC1 DR
            {
                return !toPeripheral && (bus.ReadDoubleWord(0x40012008) & 0x100) != 0 && (bus.ReadDoubleWord(0x40012000) & 2) != 0;
            }
            return null;
        }

        private void Move(IBusController bus, Stream s, uint dir)
        {
            if(s.Ndtr == 1 && (s.Cr & CIRC) == 0 && dir != 2)
            {
                SimoraDmaAsk.Last(machine, s.Per);
            }
            var psize = 1 << (int)((s.Cr >> 11) & 3);
            var msize = 1 << (int)((s.Cr >> 13) & 3);
            ulong src = dir == 0 ? s.Per : s.Mem;
            ulong dst = dir == 0 ? s.Mem : s.Per;
            var ssize = dir == 0 ? psize : msize;
            var dsize = dir == 0 ? msize : psize;
            uint v = ssize == 1 ? bus.ReadByte(src) : ssize == 2 ? bus.ReadWord(src) : bus.ReadDoubleWord(src);
            if(dsize == 1) { bus.WriteByte(dst, (byte)v); }
            else if(dsize == 2) { bus.WriteWord(dst, (ushort)v); }
            else { bus.WriteDoubleWord(dst, v); }
            var pinc = (s.Cr & (1u << 9)) != 0;
            var minc = (s.Cr & (1u << 10)) != 0;
            if(pinc) { s.Per += (uint)psize; }
            if(minc) { s.Mem += (uint)msize; }
            s.Ndtr--;
            s.Done++;
            if(s.Done * 2 == s.Total)
            {
                s.Flags |= HTIF;
            }
            if(s.Ndtr == 0)
            {
                s.Flags |= TCIF;
                if((s.Cr & CIRC) != 0)
                {
                    s.Ndtr = s.Total;
                    s.Mem = s.M0ar;
                    s.Per = s.Par;
                    s.Done = 0;
                }
                else
                {
                    s.Cr &= ~EN;
                }
            }
        }

        private void UpdateIrqs()
        {
            for(var i = 0; i < 8; i++)
            {
                var s = streams[i];
                var on = ((s.Cr & (1u << 4)) != 0 && (s.Flags & TCIF) != 0) || ((s.Cr & (1u << 3)) != 0 && (s.Flags & HTIF) != 0);
                Connections[i].Set(on);
            }
        }

        private class Stream
        {
            public uint Cr, Ndtr, Par, M0ar, M1ar, Fcr, Flags, Total, Mem, Per, Done;
        }

        private const uint EN = 1, CIRC = 1u << 8, HTIF = 1u << 4, TCIF = 1u << 5;
        private static readonly int[] Shift = { 0, 6, 16, 22 };
        private static readonly uint[] SpiBases = { 0x40013000, 0x40003800, 0x40003C00, 0x40013400, 0x40015000 };
        private static readonly uint[] UsartBases = { 0x40011000, 0x40004400, 0x40004800, 0x40011400 };
        private static readonly uint[] F7UsartBases = { 0x40011000, 0x40004400, 0x40004800, 0x40011400, 0x40004C00, 0x40005000, 0x40007800, 0x40007C00 };
        private readonly IMachine machine;
        private readonly Stream[] streams = new Stream[8];
        private readonly LimitTimer tick;
    }
}
