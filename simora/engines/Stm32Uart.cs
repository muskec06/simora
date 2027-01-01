// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the USART, UART and LPUART of the STM32 with the time that a byte takes, both ways. Renode's two models send a byte the moment it is written and
// keep what comes in a queue without an end, so a log cost nothing, a driver pin of an RS-485 line could drop too early and no byte was ever overrun.
//   usart1: UART.SimoraStm32Uart @ sysbus 0x40011000 { old: true }          SR, DR (F1, F4, L1: RM0008 27.6, RM0383 19.6, RM0038 27.6)
//   usart1: UART.SimoraStm32Uart @ sysbus 0x40011000                        ISR, RDR, TDR (F7, L4, G0, G4, C0, H7: RM0410 34.8, RM0351 40.8, RM0440 37.8)
//   { fifo: 8 }   the depth that CR1.FIFOEN turns on (16 on the H7); { lowPowerMode: true } LPUART: baud = 256 x clock / BRR
// A byte written goes from TDR to the shift register when that is free (TXE), and is on the line for its start bit, data, parity and stop bits at clock / BRR
// (OVER8 and PRESC too); TC comes with the end of the last one. A byte from outside takes as long at the receiver's own rate, then sets RXNE; one more before the
// firmware has read the last sets ORE and is lost (OVRDIS: replaces it). IDLE comes one frame after the last byte, RTOF after RTOR's bits, CMF with the byte that is ADD.
// Flags of the old layout are cleared as there: TC by a read of SR and a write to DR, or a 0; ORE, IDLE, PE and FE by a read of SR and then of DR.
// Not modelled: break, mute mode, the idle frame after TE, auto-baud, half duplex, CTS and RTS, LIN, IrDA, smartcard, the synchronous clock, waking from STOP by a byte.
using System;
using System.Collections.Generic;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.UART
{
    public class SimoraStm32Uart : UARTBase, IDoubleWordPeripheral, IWordPeripheral, IBytePeripheral, IKnownSize
    {
        public SimoraStm32Uart(IMachine machine, uint frequency = 180000000, bool old = false, bool lowPowerMode = false, int fifo = 0) : base(machine)
        {
            this.machine = machine;
            this.frequency = frequency;
            this.old = old;
            low = lowPowerMode;
            depth = Math.Max(1, fifo);
            hasFifo = fifo > 0;
            IRQ = new GPIO();
            tx = Clock("simora-stm32-uart-tx", Sent);
            rx = Clock("simora-stm32-uart-rx", Arrived);
            quiet = Clock("simora-stm32-uart-idle", () => { quiet.Enabled = false; flags |= Idle; Update(); });
            silent = Clock("simora-stm32-uart-rto", () => { silent.Enabled = false; flags |= Rtof; Update(); });
            Clear();
        }

        public long Size { get { return 0x100; } }
        public GPIO IRQ { get; private set; }
        public override Bits StopBits { get { var s = cr2 >> 12 & 3; return s == 0 ? Bits.One : s == 1 ? Bits.Half : s == 2 ? Bits.Two : Bits.OneAndAHalf; } }
        public override Parity ParityBit { get { return (cr1 & Pce) == 0 ? Parity.None : (cr1 & 0x200) != 0 ? Parity.Odd : Parity.Even; } }
        public override uint BaudRate { get { return (uint)Math.Round(Rate()); } }

        public override void Reset()
        {
            base.Reset();
            Clear();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(old)
            {
                switch(offset)
                {
                case 0x00: seen = true; return flags | (received.Count > 0 ? Rxne : 0) | (Room ? Txe : 0);
                case 0x04: if(seen) { flags &= ~(Ore | Fe | Idle | Pe); seen = false; } return Take();
                case 0x08: return brr;
                case 0x0C: return cr1;
                case 0x10: return cr2;
                case 0x14: return cr3;
                case 0x18: return gtpr;
                default: return 0;
                }
            }
            switch(offset)
            {
            case 0x00: return cr1;
            case 0x04: return cr2;
            case 0x08: return cr3;
            case 0x0C: return brr;
            case 0x10: return gtpr;
            case 0x14: return rtor;
            case 0x1C: return Status();
            case 0x24: return Take();
            case 0x28: return lastSent;
            case 0x2C: return presc;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(old)
            {
                switch(offset)
                {
                case 0x00:
                    if((value & Tc) == 0) { flags &= ~Tc; }
                    if((value & Rxne) == 0) { received.Clear(); }
                    Update();
                    break;
                case 0x04: if(seen) { flags &= ~Tc; seen = false; } Give(value); break;
                case 0x08: brr = value & 0xFFFF; break;
                case 0x0C: Control(value & 0xBFFF); break;
                case 0x10: cr2 = value & 0x7F7F; Modes(); break;
                case 0x14: cr3 = value & 0xFFF; Modes(); Update(); Ask(); break;
                case 0x18: gtpr = value & 0xFFFF; break;
                }
                return;
            }
            switch(offset)
            {
            case 0x00: Control(value); break;
            case 0x04: cr2 = value; Modes(); break;
            case 0x08: cr3 = value; Modes(); Update(); Ask(); break;
            case 0x0C: brr = value & (low ? 0xFFFFFu : 0xFFFFu); break;
            case 0x10: gtpr = value & 0xFFFF; break;
            case 0x14: rtor = value; break;
            case 0x18:
                if((value & 8) != 0) { received.Clear(); }                                    // RXFRQ
                if((value & 0x10) != 0) { waiting.Clear(); if(!tx.Enabled) { flags |= Tc; } } // TXFRQ
                Update();
                break;
            case 0x20: flags &= ~(value & (Pe | Fe | Ore | Idle | Tc | Rtof | Cmf)); Update(); break;
            case 0x28: flags &= ~Tc; lastSent = value & 0x1FF; Give(value); break;
            case 0x2C: presc = value & 0xF; break;
            }
        }

        public ushort ReadWord(long offset) { return (ushort)(ReadDoubleWord(offset & ~3L) >> (int)(offset & 3) * 8); }
        public byte ReadByte(long offset) { return (byte)(ReadDoubleWord(offset & ~3L) >> (int)(offset & 3) * 8); }
        public void WriteWord(long offset, ushort value) { Part(offset, value, 0xFFFF); }
        public void WriteByte(long offset, byte value) { Part(offset, value, 0xFF); }

        public void Transceiver(string port, int pin) { rs485 = new SimoraTransceiver(machine, this, port, pin); }   // again after Load
        public void OtherRate(double hz) { other = new SimoraOtherSide(machine, this, hz); }

        // For the DMA (Stm32DmaAsk.cs): does the data register there want, or have, an item now?
        public bool DmaAsks(bool toPeripheral, long offset)
        {
            return offset == (old ? 0x04 : toPeripheral ? 0x28 : 0x24) && (toPeripheral ? (cr3 & 0x80) != 0 && On(Te) && Room : (cr3 & 0x40) != 0 && received.Count > 0);
        }

        public void DmaLast()
        {
        }

        protected override void CharWritten()        // a byte from outside is in the base class's queue: put it on the line
        {
            if(!rx.Enabled) { Run(rx, Coming() + (rs485 == null ? 0 : rs485.Wait * Rate())); }
        }

        protected override void QueueEmptied()
        {
        }

        private bool Fifo { get { return hasFifo && (cr1 & 1u << 29) != 0; } }
        private int Depth { get { return Fifo ? depth : 1; } }
        private bool Dem { get { return !old && (cr3 & 1u << 14) != 0; } }                    // the unit works DE itself
        private bool Room { get { return waiting.Count < Depth; } }

        private bool On(uint direction)
        {
            return (cr1 & (old ? 1u << 13 : 1u)) != 0 && (cr1 & direction) != 0;
        }

        private void Part(long offset, uint value, uint mask)
        {
            var at = offset & ~3L;
            var shift = (int)(offset & 3) * 8;
            var whole = old ? at <= 0x04 : at == 0x28 || at == 0x18 || at == 0x20;            // flags and data: no read before
            var rest = whole ? (old && at == 0 ? ~(mask << shift) : 0) : ReadDoubleWord(at) & ~(mask << shift);
            WriteDoubleWord(at, rest | value << shift);
        }

        private void Control(uint value)
        {
            var was = cr1;
            cr1 = value;
            if(!On(Te)) { waiting.Clear(); }
            if(!On(Re)) { received.Clear(); }
            if(!old && (was & 1) != 0 && (value & 1) == 0) { flags = Tc; tx.Enabled = false; quiet.Enabled = silent.Enabled = false; }   // UE off: the flags go
            Modes();
            Update();
            Ask();
        }

        private void Modes()
        {
            var what = (cr2 & 1u << 14) != 0 ? "LIN" : (cr3 & 2) != 0 ? "IrDA" : (cr3 & 0x20) != 0 ? "smartcard" : (cr3 & 8) != 0 ? "half duplex"
                : !old && (cr2 & 1u << 20) != 0 ? "auto-baud" : (cr3 & 0x200) != 0 ? "CTS" : "";
            if(what != "" && what != said) { this.Log(LogLevel.Warning, "Simora: {0} is not modelled on this UART", what); }
            said = what;
        }

        private uint Status()
        {
            var isr = flags | (received.Count > 0 ? Rxne : 0) | (Room ? Txe : 0);
            if(tx.Enabled || rx.Enabled) { isr |= 1u << 16; }                                 // BUSY: a byte is on the line
            if(On(Te)) { isr |= 1u << 21; }                                                   // TEACK, REACK
            if(On(Re)) { isr |= 1u << 22; }
            if(Fifo)
            {
                if(waiting.Count == 0) { isr |= 1u << 23; }                                   // TXFE
                if(received.Count >= depth) { isr |= 1u << 24; }                              // RXFF
                if(received.Count >= Level(cr3 >> 25 & 7)) { isr |= 1u << 26; }               // RXFT
                if(depth - waiting.Count >= Level(cr3 >> 29 & 7)) { isr |= 1u << 27; }        // TXFT
            }
            return isr;
        }

        private int Level(uint code)                 // CR3.RXFTCFG, TXFTCFG: an eighth, a quarter, half, three quarters, seven eighths, all
        {
            return Math.Max(1, code == 0 ? depth / 8 : code == 1 ? depth / 4 : code == 2 ? depth / 2 : code == 3 ? depth * 3 / 4 : code == 4 ? depth * 7 / 8 : depth);
        }

        private void Give(uint value)
        {
            if(!On(Te)) { Update(); return; }
            if(!Room)                                // the old layout overwrites DR; a full FIFO takes nothing
            {
                this.Log(LogLevel.Warning, "Simora: a byte written before the last one had left the data register (TXE): one is lost");
                if(Fifo) { Update(); return; }
                waiting.Clear();
            }
            waiting.Enqueue(value & Mask());
            if(!tx.Enabled) { Next(); }
            Update();
        }

        private void Next()
        {
            shifting = waiting.Dequeue();
            if(rs485 != null) { rs485.Begin(Dem, Rate()); }
            Run(tx, Frame());
        }

        private void Sent()                          // the end of the last stop bit
        {
            tx.Enabled = false;
            if(rs485 == null || rs485.End(ref shifting, DataBits(), Frame())) { Leave(); }
            if(waiting.Count > 0) { Next(); }
            else { flags |= Tc; }
            Update();
            Ask();
        }

        private void Leave()
        {
            if(other == null || Rate() <= 0) { TransmitCharacter((byte)shifting); return; }
            foreach(var heard in other.Hear(shifting, DataBits(), Rate(), true))
            {
                if(heard.Item2) { TransmitCharacter((byte)heard.Item1); }
            }
        }

        private double Coming() { return other == null || Rate() <= 0 ? Frame() : Frame() * Rate() / other.Rate; }        // bit times of this side while a byte of the other comes

        private void Arrived()
        {
            rx.Enabled = false;
            byte value;
            if(!TryGetCharacter(out value)) { return; }
            if(Count > 0) { Run(rx, Coming()); }
            if(rs485 != null && !rs485.Hears(Dem && tx.Enabled)) { return; }
            if(!On(Re)) { return; }
            if(other == null || Rate() <= 0) { Accept(value & Mask()); return; }
            foreach(var heard in other.Hear(value & Mask(), DataBits(), Rate(), false))
            {
                if(!heard.Item2) { flags |= Fe; }                                             // no stop bit
                Accept(heard.Item1);
            }
        }

        private void Accept(uint got)
        {
            if((cr1 & Pce) != 0)                     // the parity bit stands above the data
            {
                var odd = 0u;
                for(var v = got; v != 0; v &= v - 1) { odd ^= 1; }
                got |= (odd ^ cr1 >> 9 & 1) << DataBits();
            }
            if(received.Count >= Depth)
            {
                if(!old && (cr3 & 1u << 12) != 0) { received.Clear(); }                       // OVRDIS
                else
                {
                    if((flags & Ore) == 0) { this.Log(LogLevel.Warning, "chip setup: {0} lacks a read in time", machine.GetLocalName(this)); }
                    flags |= Ore;
                    Quiet();
                    Update();
                    return;
                }
            }
            received.Enqueue(got);
            if(!old && (cr2 >> 24 & 0xFF) == (got & 0xFF)) { flags |= Cmf; }
            Quiet();
            Update();
            Ask();
        }

        private void Quiet()
        {
            Run(quiet, Frame());
            if(!old && (cr2 & 1u << 23) != 0 && (rtor & 0xFFFFFF) != 0) { Run(silent, rtor & 0xFFFFFF); }
            if(rx.Enabled) { quiet.Enabled = silent.Enabled = false; }          // the next byte follows at once
        }

        private uint Take()
        {
            if(received.Count > 0) { last = received.Dequeue(); }
            Update();
            return last;
        }

        private int DataBits()
        {
            var nine = (cr1 & 1u << 12) != 0;
            var seven = !old && (cr1 & 1u << 28) != 0;
            return (nine ? 9 : seven ? 7 : 8) - ((cr1 & Pce) != 0 ? 1 : 0);
        }

        private uint Mask()
        {
            return (1u << DataBits()) - 1;
        }

        private double Frame()
        {
            var stop = cr2 >> 12 & 3;
            return 1 + DataBits() + ((cr1 & Pce) != 0 ? 1 : 0) + (stop == 0 ? 1 : stop == 1 ? 0.5 : stop == 2 ? 2 : 1.5);
        }

        private double Rate()
        {
            if(brr == 0) { return 0; }
            var clock = (double)frequency / (old ? 1 : Dividers[Math.Min(presc, 11)]);
            if(low) { return 256 * clock / brr; }
            if((cr1 & 0x8000) == 0) { return clock / brr; }
            return old ? clock / ((brr >> 4 << 3) | (brr & 7)) : 2 * clock / ((brr & 0xFFF0) | (brr & 7) << 1);
        }

        private void Ask()                           // the DMA looks at the units now and then; a fast line cannot wait for that
        {
            if((cr3 & 0xC0) == 0) { return; }
            foreach(var name in new[] { "sysbus.dma1", "sysbus.dma2" })
            {
                IPeripheral dma;
                if(machine.TryGetByName(name, out dma) && dma.GetType().Name.StartsWith("SimoraStm32")) { ((IGPIOReceiver)dma).OnGPIO(101, true); }
            }
        }

        private void Update()
        {
            var on = (Room && (cr1 & 0x80) != 0) || ((flags & Tc) != 0 && (cr1 & 0x40) != 0) || ((flags & Idle) != 0 && (cr1 & 0x10) != 0)
                || ((received.Count > 0 || (flags & Ore) != 0) && (cr1 & 0x20) != 0) || ((flags & (Ore | Fe)) != 0 && (cr3 & 1) != 0);
            if(!old)
            {
                var isr = Status();
                on |= ((flags & Rtof) != 0 && (cr1 & 1u << 26) != 0) || ((flags & Cmf) != 0 && (cr1 & 1u << 14) != 0)
                    || (Fifo && (((isr & 1u << 23) != 0 && (cr1 & 1u << 30) != 0) || ((isr & 1u << 24) != 0 && (cr1 & 1u << 31) != 0)
                                 || ((isr & 1u << 26) != 0 && (cr3 & 1u << 28) != 0) || ((isr & 1u << 27) != 0 && (cr3 & 1u << 23) != 0)));
            }
            IRQ.Set(on && (cr1 & (old ? 1u << 13 : 1u)) != 0);
        }

        private void Run(LimitTimer timer, double bits)
        {
            var rate = Rate();
            if(rate <= 0) { rate = frequency / 16.0; }                                        // BRR 0: no rate at all; the byte must not stand for ever
            timer.Limit = Math.Max(1, (ulong)Math.Round(bits * 48000000 / rate));
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 48000000, this, name, 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private void Clear()
        {
            foreach(var timer in new[] { tx, rx, quiet, silent })
            {
                timer.Reset();
                timer.EventEnabled = true;
            }
            cr1 = cr2 = cr3 = brr = gtpr = rtor = presc = last = lastSent = shifting = 0;
            flags = Tc;
            seen = false;
            said = "";
            waiting.Clear();
            received.Clear();
            IRQ.Set(false);
        }

        private const uint Pe = 1, Fe = 2, Ore = 8, Idle = 0x10, Rxne = 0x20, Tc = 0x40, Txe = 0x80, Rtof = 0x800, Cmf = 0x20000, Re = 4, Te = 8, Pce = 0x400;
        private static readonly int[] Dividers = { 1, 2, 4, 6, 8, 10, 12, 16, 32, 64, 128, 256 };

        private readonly IMachine machine;
        [Transient]
        private SimoraTransceiver rs485;
        [Transient]
        private SimoraOtherSide other;
        private uint frequency;                      // ClockTree.cs writes it
        private readonly bool old, low, hasFifo;
        private readonly int depth;
        private readonly LimitTimer tx, rx, quiet, silent;
        private readonly Queue<uint> waiting = new Queue<uint>(), received = new Queue<uint>();
        private uint cr1, cr2, cr3, brr, gtpr, rtor, presc, flags, last, lastSent, shifting;
        private bool seen;
        private string said;
    }
}
