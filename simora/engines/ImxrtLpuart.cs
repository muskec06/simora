// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the LPUART of the i.MX RT1064 with the time that a byte takes, both ways. Renode's NXP_LPUART sends a byte the moment it is written and keeps what comes in
// a queue without an end. Registers and bits: NXP's device header (PERI_LPUART.h of the MCUXpresso SDK), FIFO of 4 words each way.
//   lpuart1: UART.SimoraImxrtLpuart @ sysbus 0x40184000
//       IRQ -> nvic@20
// Bit rate = UART_CLK_ROOT / (OSR + 1) / SBR; the root follows CCM_CSCDR1: PLL3 / 6 = 80 MHz or the 24 MHz crystal, over PODF + 1. A byte goes from the FIFO to the
// shift register when that is free and is on the line for its start, data, parity and stop bits; TDRE: the FIFO holds no more than WATER.TXWATER; TC: the line is quiet.
// A byte from outside takes as long at the receiver's own rate; RDRF: the FIFO holds more than WATER.RXWATER (or some and the line is idle, FIFO.RXIDEN). One that finds
// no room sets OR and is lost, and so is every later one until the firmware clears OR. A byte sent before BAUD was ever written is told once: the rate is that of the reset.
// TxAsk and RxAsk are the requests to the DMA (BAUD.TDMAE with TDRE, RDMAE with RDRF; ImxrtEdma.cs).
// Not modelled: break, match addresses, wake-up, CTS and RTS, IrDA, loop and single wire, the receiver's edge flag.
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
    public class SimoraImxrtLpuart : UARTBase, IBytePeripheral, IWordPeripheral, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtLpuart(IMachine machine) : base(machine)
        {
            this.machine = machine;
            IRQ = new GPIO();
            TxAsk = new GPIO();
            RxAsk = new GPIO();
            tx = Clock("simora-lpuart-tx", Sent);
            rx = Clock("simora-lpuart-rx", Arrived);
            quiet = Clock("simora-lpuart-idle", () => { quiet.Enabled = false; flags |= Idle; Update(); });
            partial = Clock("simora-lpuart-rxiden", () => { partial.Enabled = false; rest = true; Update(); });
            Clear();
        }

        public long Size { get { return 0x4000; } }
        public GPIO IRQ { get; private set; }
        public GPIO TxAsk { get; private set; }
        public GPIO RxAsk { get; private set; }
        public override Bits StopBits { get { return (baud & 1u << 13) != 0 ? Bits.Two : Bits.One; } }
        public override Parity ParityBit { get { return (ctrl & 2) == 0 ? Parity.None : (ctrl & 1) != 0 ? Parity.Odd : Parity.Even; } }
        public override uint BaudRate { get { return (uint)Math.Round(Rate()); } }

        public override void Reset()
        {
            base.Reset();
            Clear();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return 0x04010003;
            case 0x04: return 0x0202;                                                         // 2^2 words each way
            case 0x08: return global;
            case 0x0C: return pincfg;
            case 0x10: return baud;
            case 0x14: return Status();
            case 0x18: return ctrl;
            case 0x1C: return Take();
            case 0x20: return match;
            case 0x24: return modir;
            case 0x28: return fifo | 0x11 | (received.Count == 0 ? 1u << 22 : 0) | (waiting.Count == 0 ? 1u << 23 : 0);
            case 0x2C: return water | (uint)waiting.Count << 8 | (uint)received.Count << 24;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x08:
                if((value & 2) != 0) { Clear(); }
                global = value & 2;
                break;
            case 0x0C: pincfg = value & 3; break;
            case 0x10:
                baud = value;
                set = true;
                Update();
                break;
            case 0x14:
                flags &= ~(value & 0xC01FC000);
                kept = value & 0x3E000000;
                Update();
                break;
            case 0x18: Control(value); break;
            case 0x1C: Give(value & 0x3FF); break;
            case 0x20: match = value & 0x03FF03FF; break;
            case 0x24: modir = value; if((value & 0x4000B) != 0) { Lost("CTS, RTS and IrDA"); } break;
            case 0x28:
                if((value & 1u << 14) != 0) { received.Clear(); rest = false; }
                if((value & 1u << 15) != 0) { waiting.Clear(); }
                fifo = value & 0x1F88 | fifo & 0x30000 & ~value;
                Update();
                break;
            case 0x2C: water = value & 0x00030003; Update(); break;
            }
        }

        // A byte or a halfword of DATA is a whole access (Renode's own translation would read DATA, and so empty the FIFO, before a write).
        public byte ReadByte(long offset) { return (byte)(ReadDoubleWord(offset & ~3L) >> (int)(offset & 3) * 8); }
        public ushort ReadWord(long offset) { return (ushort)(ReadDoubleWord(offset & ~3L) >> (int)(offset & 2) * 8); }
        public void WriteByte(long offset, byte value) { Part(offset, value, 0xFF); }
        public void WriteWord(long offset, ushort value) { Part(offset, value, 0xFFFF); }

        private void Part(long offset, uint value, uint mask)
        {
            var at = (int)(offset & 3) * 8;
            offset &= ~3L;
            var rest = offset == 0x1C ? 0 : offset == 0x14 ? kept : ReadDoubleWord(offset);   // the flags of STAT are cleared by a 1
            WriteDoubleWord(offset, rest & ~(mask << at) | value << at);
        }

        public void Transceiver(string port, int pin) { rs485 = new SimoraTransceiver(machine, this, port, pin); }   // again after Load
        public void OtherRate(double hz) { other = new SimoraOtherSide(machine, this, hz); }

        protected override void CharWritten()        // a byte from outside is in the base class's queue: put it on the line
        {
            if(!rx.Enabled) { Run(rx, Coming() + (rs485 == null ? 0 : rs485.Wait * Rate())); }
        }

        protected override void QueueEmptied()
        {
        }

        private int TxDepth { get { return (fifo & 0x80) != 0 ? 4 : 1; } }
        private int RxDepth { get { return (fifo & 8) != 0 ? 4 : 1; } }
        private bool Due { get { return received.Count > (int)Math.Min(water >> 16 & 3, RxDepth - 1) || (rest && received.Count > 0); } }

        private void Lost(string what)
        {
            if(said == what) { return; }
            this.Log(LogLevel.Warning, "Simora: {0} is not modelled on this UART", what);
            said = what;
        }

        private void Control(uint value)
        {
            ctrl = value;
            if((ctrl & Te) == 0) { waiting.Clear(); }
            if((ctrl & Re) == 0) { received.Clear(); rest = false; quiet.Enabled = partial.Enabled = false; }
            if((ctrl & 0x80) != 0) { Lost("loop mode"); }
            Update();
        }

        private uint Status()
        {
            return flags | kept | (rx.Enabled ? 1u << 24 : 0) | (waiting.Count <= (int)Math.Min(water & 3, TxDepth - 1) ? Tdre : 0)
                | (waiting.Count == 0 && !tx.Enabled ? Tc : 0) | (Due ? Rdrf : 0);
        }

        private void Give(uint value)
        {
            if((ctrl & Te) == 0) { return; }
            if(!set)
            {
                this.Log(LogLevel.Warning, "chip setup: {0} lacks a baud rate", machine.GetLocalName(this));
                set = true;
            }
            if(waiting.Count >= TxDepth)
            {
                fifo |= 1u << 17;                    // TXOF
                this.Log(LogLevel.Warning, "Simora: a byte written while the transmitter had no room (TDRE): one is lost");
                Update();
                return;
            }
            waiting.Enqueue(value & Mask());
            if(!tx.Enabled) { Next(); }
            Update();
        }

        private void Next()
        {
            shifting = waiting.Dequeue();
            if(rs485 != null) { rs485.Begin(false, Rate()); }
            Run(tx, Frame());
        }

        private void Sent()                          // the end of the last stop bit
        {
            tx.Enabled = false;
            if(rs485 == null || rs485.End(ref shifting, DataBits(), Frame())) { Leave(); }
            if(waiting.Count > 0) { Next(); }
            Update();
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
            if(rs485 != null && !rs485.Hears(false)) { return; }
            if((ctrl & Re) == 0) { return; }
            if(other == null || Rate() <= 0) { Accept(value & Mask()); return; }
            foreach(var heard in other.Hear(value & Mask(), DataBits(), Rate(), false))
            {
                if(!heard.Item2) { flags |= Fe; }                                             // no stop bit
                Accept(heard.Item1 | (heard.Item2 ? 0 : 1u << 13));
            }
        }

        private void Accept(uint got)
        {
            if((flags & Or) != 0 || received.Count >= RxDepth)
            {
                if((flags & Or) == 0) { this.Log(LogLevel.Warning, "chip setup: {0} lacks a read in time", machine.GetLocalName(this)); }
                flags |= Or;
            }
            else
            {
                if((ctrl & 2) != 0)                  // the parity bit stands above the data
                {
                    var odd = 0u;
                    for(var v = got & Mask(); v != 0; v &= v - 1) { odd ^= 1; }
                    got |= (odd ^ ctrl & 1) << DataBits();
                }
                received.Enqueue(got);
            }
            rest = false;
            Run(quiet, Frame() * (1 << (int)(ctrl >> 8 & 7)));
            var wait = fifo >> 10 & 7;
            partial.Enabled = false;
            if(wait != 0) { Run(partial, Frame() * (1 << (int)(wait - 1))); }
            if(rx.Enabled) { quiet.Enabled = partial.Enabled = false; }                       // the next byte follows at once
            Update();
        }

        private uint Take()
        {
            if(received.Count == 0)
            {
                if((fifo & 1u << 8) != 0) { fifo |= 1u << 16; }                               // RXUF
                return 1u << 12;
            }
            var got = received.Dequeue();
            Update();
            return got;
        }

        private int DataBits()
        {
            return ((baud & 1u << 29) != 0 ? 10 : (ctrl & 0x800) != 0 ? 7 : (ctrl & 0x10) != 0 ? 9 : 8) - ((ctrl & 2) != 0 ? 1 : 0);
        }

        private uint Mask()
        {
            return (1u << DataBits()) - 1;
        }

        private double Frame()
        {
            return 1 + DataBits() + ((ctrl & 2) != 0 ? 1 : 0) + ((baud & 1u << 13) != 0 ? 2 : 1);
        }

        private double Rate()
        {
            var divider = baud & 0x1FFF;
            if(divider == 0) { return 0; }
            var root = machine.SystemBus.ReadDoubleWord(0x400FC024);
            var over = baud >> 24 & 0x1F;
            return ((root & 0x40) != 0 ? 24000000.0 : 80000000.0) / ((root & 0x3F) + 1) / (over == 0 ? 16 : over + 1) / divider;
        }

        private void Update()
        {
            var now = Status();
            IRQ.Set(((now & (Tdre | Tc | Rdrf | Idle)) & ctrl) != 0                           // TIE, TCIE, RIE and ILIE stand where their flags do
                || ((flags & Or) != 0 && (ctrl & 1u << 27) != 0) || ((flags & Fe) != 0 && (ctrl & 1u << 25) != 0)
                || (fifo >> 8 & fifo >> 16 & 3) != 0);
            TxAsk.Set((baud & 1u << 23) != 0 && (ctrl & Te) != 0 && (Status() & Tdre) != 0);  // the DMA answers at once, in here
            RxAsk.Set((baud & 1u << 21) != 0 && (Status() & Rdrf) != 0);
        }

        private void Run(LimitTimer timer, double bits)
        {
            var rate = Rate();
            if(rate <= 0) { rate = 5000000; }                                                 // SBR 0: no rate at all; the byte must not stand for ever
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
            foreach(var timer in new[] { tx, rx, quiet, partial })
            {
                timer.Reset();
                timer.EventEnabled = true;
            }
            global = pincfg = ctrl = match = modir = fifo = water = flags = kept = shifting = 0;
            baud = 0x0F000004;                       // 16 samples a bit, divider 4
            set = rest = false;
            said = "";
            waiting.Clear();
            received.Clear();
            IRQ.Set(false);
            TxAsk.Set(false);
            RxAsk.Set(false);
        }

        private const uint Fe = 1u << 17, Or = 1u << 19, Idle = 1u << 20, Rdrf = 1u << 21, Tc = 1u << 22, Tdre = 1u << 23, Re = 1u << 18, Te = 1u << 19;

        private readonly IMachine machine;
        [Transient]
        private SimoraTransceiver rs485;
        [Transient]
        private SimoraOtherSide other;
        private readonly LimitTimer tx, rx, quiet, partial;
        private readonly Queue<uint> waiting = new Queue<uint>(), received = new Queue<uint>();
        private uint global, pincfg, baud, ctrl, match, modir, fifo, water, flags, kept, shifting;
        private bool set, rest;                      // rest: RXIDEN's time is over, what the FIFO holds is told
        private string said;
    }
}
