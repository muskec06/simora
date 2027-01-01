// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a serial port of the nRF52840 for Renode, UART and UARTE in one unit as on the chip (nRF52840 Product
// Specification v1.1, chapters 6.33 and 6.34): ENABLE 4 is the UART with RXD and TXD registers, 8 the UARTE with DMA.
// Renode's own model is one or the other for good, sends without time and has no SHORTS. renode.py loads this file with
// `include @NrfUart.cs` and puts `UART.SimoraNrfUart` in the platform.
//
// Every byte takes its time both ways (start, 8 data, parity, stop bits at BAUDRATE x 16 MHz / 2^32). Received bytes go
// through a FIFO of 6 (6.33 gives the size, taken for UARTE too); a byte more sets ERROR with OVERRUN. PTR and MAXCNT are
// double-buffered: taken at the START tasks. SHORTS: ENDRX to STARTRX and to STOPRX.
// Strict: DMA only from and to RAM, the pin of a direction that is started must be connected, no STARTTX or TXD write while
// a byte is on the wire. A byte that comes while the receiver is off is lost.
// Not modelled: flow control, SUSPEND, framing and parity errors, the four bytes after STOPRX.
using System;
using System.Collections.Generic;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Miscellaneous;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.UART
{
    public class SimoraNrfUart : UARTBase, IDoubleWordPeripheral, IKnownSize, INRFEventProvider
    {
        public SimoraNrfUart(IMachine machine, bool plain = true) : base(machine)
        {
            this.machine = machine;
            this.plain = plain;     // UARTE1 has no UART behind it
            IRQ = new GPIO();
            tx = Clock("simora-nrf-uart-tx", Sent);
            rx = Clock("simora-nrf-uart-rx", Arrived);
            Clear();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public bool Strict { get; set; } = true;     // false (lenient board): PSEL is not asked
        public event Action<uint> EventTriggered;
        public override Bits StopBits { get { return (config & 0x10) != 0 ? Bits.Two : Bits.One; } }
        public override Parity ParityBit { get { return (config & 0xE) == 0xE ? Parity.Even : Parity.None; } }
        public override uint BaudRate { get { return (uint)(((ulong)baud * 16000000 + (1UL << 31)) >> 32); } }

        public override void Reset()
        {
            base.Reset();
            Clear();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x100 && offset < 0x180)
            {
                return (events >> (int)((offset - 0x100) / 4)) & 1;
            }
            switch(offset)
            {
            case 0x200: return shorts;
            case 0x300: case 0x304: case 0x308: return inten;
            case 0x480: return errors;
            case 0x500: return enable;
            case 0x508: return psel[0];
            case 0x50C: return psel[1];
            case 0x510: return psel[2];
            case 0x514: return psel[3];
            case 0x518: return ReadRxd();
            case 0x524: return baud;
            case 0x534: return rxPtr;
            case 0x538: return rxMax;
            case 0x53C: return rxAmount;
            case 0x544: return txPtr;
            case 0x548: return txMax;
            case 0x54C: return txAmount;
            case 0x56C: return config;
            default: return 0;
            }
        }

        public void Transceiver(string port, int pin) { rs485 = new SimoraTransceiver(machine, this, port, pin); }   // again after Load
        public void OtherRate(double hz) { other = new SimoraOtherSide(machine, this, hz); }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x100 && offset < 0x180)
            {
                var bit = 1u << (int)((offset - 0x100) / 4);
                events = (value & 1) != 0 ? events | bit : events & ~bit;
                Update();
                return;
            }
            switch(offset)
            {
            case 0x000: if((value & 1) != 0) { StartRx(); } break;
            case 0x004: if((value & 1) != 0) { StopRx(); } break;
            case 0x008: if((value & 1) != 0) { StartTx(); } break;
            case 0x00C: if((value & 1) != 0) { StopTx(); } break;
            case 0x02C: if((value & 1) != 0) { FlushRx(); } break;
            case 0x200: shorts = value & 0x78; break;
            case 0x300: inten = value; Update(); break;
            case 0x304: inten |= value; Update(); break;
            case 0x308: inten &= ~value; Update(); break;
            case 0x480: errors &= ~value; break;
            case 0x500: Enable(value & 0xF); break;
            case 0x508: Pin(0, value); break;
            case 0x50C: Pin(1, value); break;
            case 0x510: Pin(2, value); break;
            case 0x514: Pin(3, value); break;
            case 0x51C: WriteTxd((byte)value); break;
            case 0x524: baud = value; break;
            case 0x534: rxPtr = value; break;
            case 0x538: rxMax = value & 0xFFFF; break;
            case 0x544: txPtr = value; break;
            case 0x548: txMax = value & 0xFFFF; break;
            case 0x56C:
                config = value & 0x1F;
                if((value & 1) != 0) { this.Log(LogLevel.Warning, "Simora: hardware flow control is not modelled"); }
                break;
            default: break;
            }
        }

        protected override void CharWritten()   // a byte from outside is in the base class's queue: put it on the wire
        {
            if(!rx.Enabled) { Run(rx, rs485 == null ? 0 : rs485.Wait); }
        }

        protected override void QueueEmptied()
        {
        }

        private bool Dma { get { return enable == 8; } }

        private void Enable(uint value)
        {
            if(value != 0 && value != 8 && !(plain && value == 4))
            {
                this.Log(LogLevel.Error, "Simora: ENABLE {0} is not a mode of this serial port", value);
                value = 0;
            }
            if(value != enable)
            {
                tx.Enabled = false;
                txOn = rxOn = rxFull = sending = false;
                fifo.Clear();
            }
            enable = value;
        }

        private void Pin(int n, uint value)
        {
            if(enable != 0) { this.Log(LogLevel.Error, "Simora: PSEL written while the serial port is enabled"); }
            psel[n] = value;
        }

        private void Lacks(string what)                  // for the report, as in ChipSetup.cs
        {
            this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", machine.GetLocalName(this), what);
        }

        private void StartTx()
        {
            if(enable == 0 || (Strict && psel[1] >> 31 != 0))
            {
                Lacks(enable == 0 ? "ENABLE" : "TXD");
                this.Log(LogLevel.Error, "Simora: STARTTX without {0}", enable == 0 ? "ENABLE" : "a TXD pin (PSEL.TXD)");
                return;
            }
            if(!Dma) { txOn = true; return; }
            if(sending) { this.Log(LogLevel.Error, "Simora: STARTTX while the last transfer still runs"); return; }
            txAt = txPtr;
            txLeft = txMax;
            txAmount = 0;
            Raise(TxStarted);
            if(txLeft != 0 && !Ram(txAt, "TXD.PTR")) { return; }
            if(txLeft == 0) { Raise(EndTx); return; }
            sending = true;
            Run(tx);
        }

        private void StopTx()
        {
            tx.Enabled = false;
            sending = txOn = false;
            if(Dma) { Raise(TxStopped); }
        }

        private void WriteTxd(byte value)
        {
            if(enable != 4 || !txOn || sending)
            {
                this.Log(LogLevel.Error, "Simora: TXD written {0}", sending ? "before TXDRDY: the byte is lost" : "without STARTTX and ENABLE 4");
                return;
            }
            txByte = value;
            sending = true;
            Run(tx);
        }

        private void Sent()
        {
            tx.Enabled = false;
            if(!sending) { return; }
            if(Dma)
            {
                Leave(machine.GetSystemBus(this).ReadByte(txAt++));
                txAmount++;
                txLeft--;
                sending = txLeft != 0;
                Raise(TxReady);
                if(sending) { Run(tx); }
                else { Raise(EndTx); }
                return;
            }
            Leave(txByte);
            sending = false;
            Raise(TxReady);
        }

        private void Leave(byte value)
        {
            uint sent = value;
            if(rs485 == null || rs485.End(ref sent, 8, FrameBits())) 
            {
                if(other == null) { TransmitCharacter((byte)sent); return; }
                foreach(var heard in other.Hear(sent, 8, BaudRate, true))
                {
                    if(heard.Item2) { TransmitCharacter((byte)heard.Item1); }
                }
            }
        }

        private void StartRx()
        {
            if(enable == 0 || (Strict && psel[3] >> 31 != 0))
            {
                Lacks(enable == 0 ? "ENABLE" : "RXD");
                this.Log(LogLevel.Error, "Simora: STARTRX without {0}", enable == 0 ? "ENABLE" : "an RXD pin (PSEL.RXD)");
                return;
            }
            if(Dma)
            {
                if(rxMax != 0 && !Ram(rxPtr, "RXD.PTR")) { return; }
                rxAt = rxPtr;
                rxLeft = rxMax;
                rxCount = 0;
                rxFull = false;
                rxOn = true;
                Raise(RxStarted);
                Store();
                return;
            }
            rxOn = true;
        }

        private void StopRx()
        {
            if(Dma && rxOn && !rxFull) { EndReception(); }
            rxOn = false;
            Raise(RxTimeout);
        }

        private void FlushRx()
        {
            if(!Dma) { return; }
            rxAt = rxPtr;
            rxLeft = rxMax;
            rxCount = 0;
            rxFull = false;
            Store();
            if(!rxFull) { EndReception(); }
        }

        private void Arrived()   // the stop bit of a byte from outside
        {
            rx.Enabled = false;
            byte value;
            if(!TryGetCharacter(out value)) { return; }
            if(Count > 0) { Run(rx); }
            if(rs485 != null && !rs485.Hears(false)) { return; }
            if(!rxOn) { this.Log(LogLevel.Debug, "Simora: byte 0x{0:X2} lost, the receiver is off", value); return; }
            if(other == null) { Accept(value); return; }
            foreach(var heard in other.Hear(value, 8, BaudRate, false))
            {
                if(!heard.Item2) { errors |= 4; Raise(Error); }          // ERRORSRC.FRAMING
                Accept((byte)heard.Item1);
            }
        }

        private void Accept(byte value)
        {
            if(fifo.Count >= 6)
            {
                this.Log(LogLevel.Warning, "Simora: receive FIFO overrun, byte 0x{0:X2} lost", value);
                errors |= 1;
                Raise(Error);
                return;
            }
            fifo.Enqueue(value);
            if(Dma) { Store(); }
            else if(fifo.Count == 1) { Raise(RxReady); }
        }

        private void Store()   // FIFO to RAM
        {
            while(!rxFull && rxLeft != 0 && fifo.Count > 0)
            {
                machine.GetSystemBus(this).WriteByte(rxAt++, fifo.Dequeue());
                rxCount++;
                rxLeft--;
                Raise(RxReady);
                if(rxLeft == 0) { EndReception(); }
            }
        }

        private void EndReception()
        {
            rxFull = true;
            rxAmount = rxCount;
            Raise(EndRx);
            if((shorts & 0x20) != 0) { StartRx(); }
            else if((shorts & 0x40) != 0) { rxOn = false; Raise(RxTimeout); }
        }

        private uint ReadRxd()
        {
            if(fifo.Count == 0) { return 0; }
            var value = fifo.Dequeue();
            if(fifo.Count > 0) { Raise(RxReady); }
            return value;
        }

        private bool Ram(uint address, string name)
        {
            if(address >> 28 == 2) { return true; }
            this.Log(LogLevel.Error, "Simora: {0} 0x{1:X8} is not in RAM: EasyDMA cannot reach it", name, address);
            return false;
        }

        private void Raise(int offset)
        {
            events |= 1u << ((offset - 0x100) / 4);
            Update();
            var handler = EventTriggered;
            if(handler != null) { handler((uint)offset); }
        }

        private void Update()
        {
            IRQ.Set((events & inten) != 0);
        }

        private uint FrameBits() { return 10u + ((config & 0xE) == 0xE ? 1u : 0u) + ((config & 0x10) != 0 ? 1u : 0u); }

        private void Run(LimitTimer timer, double pause = 0)
        {
            if(baud == 0) { this.Log(LogLevel.Error, "Simora: BAUDRATE is 0"); return; }
            timer.Limit = Math.Max(1, ((ulong)FrameBits() << 32) / baud + (ulong)(pause * 16000000));
            if(timer == rx && other != null) { timer.Limit = (ulong)((FrameBits() / other.Rate + pause) * 16000000); }
            if(timer == tx && rs485 != null) { rs485.Begin(false, BaudRate); }
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 16000000, this, name, 1, Direction.Descending, false,
                                       WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private void Clear()
        {
            tx.Reset();
            rx.Reset();
            tx.EventEnabled = rx.EventEnabled = true;
            events = inten = shorts = errors = enable = config = 0;
            rxPtr = rxMax = rxAmount = rxAt = rxLeft = rxCount = txPtr = txMax = txAmount = txAt = txLeft = 0;
            baud = 0x04000000;
            for(var i = 0; i < psel.Length; i++) { psel[i] = 0xFFFFFFFF; }
            sending = txOn = rxOn = rxFull = false;
            fifo.Clear();
            IRQ.Set(false);
        }

        private const int RxReady = 0x108, EndRx = 0x110, TxReady = 0x11C, EndTx = 0x120, Error = 0x124, RxTimeout = 0x144,
                          RxStarted = 0x14C, TxStarted = 0x150, TxStopped = 0x158;

        private readonly IMachine machine;
        [Transient]
        private SimoraTransceiver rs485;
        [Transient]
        private SimoraOtherSide other;
        private readonly bool plain;
        private readonly LimitTimer tx, rx;
        private readonly Queue<byte> fifo = new Queue<byte>();
        private readonly uint[] psel = new uint[4];
        private uint events, inten, shorts, errors, enable, config, baud;
        private uint rxPtr, rxMax, rxAmount, rxAt, rxLeft, rxCount, txPtr, txMax, txAmount, txAt, txLeft;
        private byte txByte;
        private bool sending, txOn, rxOn, rxFull;
    }
}
