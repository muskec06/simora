// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the USB OTG full-speed unit of the STM32F4 and L4 as a device (RM0383 22, RM0351 47) and a computer at the other end of the cable. Renode has no such unit:
// a firmware with its Serial on USB stopped in the error handler of its clock or USB setup.
//   usb: UART.SimoraStm32Otg @ sysbus 0x50000000        IRQ -> nvic@67        Pins "DM:...;DP:..." (the format of ChipSetup.cs)
// The computer does what Linux does with a serial port: 100 ms after the pull-up of D+ it resets the bus, reads the descriptors, gives an address, chooses configuration 1,
// sets 115200 8N1 and, when a terminal opens the port, DTR and RTS. Only then it asks the bulk endpoint for data. To the rest of Simora it is a UART: what the
// firmware sends are its characters, and characters written to it go to the firmware.
//   Cable 2: a terminal has the port open (from the start); 1: a computer, but no terminal; 0: no computer
// A packet takes its time at 12 Mbit/s; a transfer that the firmware is not ready for is asked again 50 us later or when the firmware gets ready.
// Without 48 MHz (0.25 %) or the pins the computer sees no device, and the log says which. Not modelled: host mode, VBUS sensing, DMA (the HS unit has it), isochronous
// transfers, suspend's clock gating and remote wake-up, battery charging, LPM.
using System;
using System.Collections.Generic;
using System.Linq;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Miscellaneous;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.UART
{
    public class SimoraStm32Otg : IUART, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32Otg(IMachine machine)
        {
            this.machine = machine;
            IRQ = new GPIO();
            turn = Clock("simora-otg-host", Turn);
            frame = Clock("simora-otg-frame", Frame);
            Clear();
        }

        public long Size { get { return 0x20000; } }
        public GPIO IRQ { get; private set; }
        public uint BaudRate { get { return 115200; } }
        public Bits StopBits { get { return Bits.One; } }
        public Parity ParityBit { get { return Parity.None; } }

        [field: Transient]
        public event Action<byte> CharReceived;

        public void Pins(string needs)
        {
            pins = needs;
        }

        public void Cable(int state)
        {
            if(cable == state)
            {
                return;
            }
            var was = cable;
            cable = state;
            if(state == 0)
            {
                stage = Stage.Away;
                control = null;
                gintsts |= Suspend;      // no frames: 3 ms later the bus counts as suspended
                suspended = true;
                Update();
            }
            else if(was == 0)
            {
                Look();
            }
            else
            {
                Kick();
            }
        }

        public void WriteChar(byte value)
        {
            typed.Enqueue(value);
            Kick();
        }

        public void Reset()
        {
            Clear();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x1000)
            {
                return Pull();
            }
            if(offset >= 0x900 && offset < 0xC00)
            {
                var ep = (int)(offset - (offset < 0xB00 ? 0x900 : 0xB00)) / 0x20;
                var e = ep < Endpoints ? (offset < 0xB00 ? ins : outs)[ep] : null;
                if(e == null)
                {
                    return 0;
                }
                switch(offset & 0x1F)
                {
                case 0x00: return e.Control;
                case 0x08: return Interrupts(e);
                case 0x10: return e.Transfer;
                case 0x18: return e.In ? (uint)Math.Max(0, Depth(ep) - e.Fifo.Count) : 0;
                default: return 0;
                }
            }
            switch(offset)
            {
            case 0x008: return gahbcfg;
            case 0x00C: return gusbcfg;
            case 0x010: return 1u << 31;                     // AHBIDL; the resets and flushes are done at once
            case 0x014: return Status();
            case 0x018: return gintmsk;
            case 0x01C: return arrived.Count > 0 ? arrived.Peek().Status : 0;
            case 0x020: return Pop();
            case 0x024: return grxfsiz;
            case 0x028: return fifos[0];
            case 0x02C: return (uint)Math.Max(0, Depth(0) - ins[0].Fifo.Count) | 8u << 16;
            case 0x038: return gccfg;
            case 0x03C: return 0x00001200;                   // CID after a reset (RM0383 22.16.2)
            case 0x800: return dcfg;
            case 0x804: return dctl;
            case 0x808: return 3u << 1 | (suspended ? 1u : 0) | FrameNumber() << 8;
            case 0x810: return diepmsk;
            case 0x814: return doepmsk;
            case 0x818: return All();
            case 0x81C: return daintmsk;
            case 0x834: return diepempmsk;
            case 0xE00: return pcgcctl;
            default: return offset >= 0x104 && offset < 0x104 + 4 * (Endpoints - 1) ? fifos[(offset - 0x100) / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x1000)
            {
                var n = (int)(offset / 0x1000) - 1;
                if(n < Endpoints)
                {
                    var fifo = ins[n].Fifo;
                    if(fifo.Count >= Depth(n))
                    {
                        this.Log(LogLevel.Warning, "Simora: a write to the full transmit FIFO {0}", n);
                        return;
                    }
                    fifo.Enqueue(value);
                    Kick();
                    Update();
                }
                return;
            }
            if(offset >= 0x900 && offset < 0xC00)
            {
                var ep = (int)(offset - (offset < 0xB00 ? 0x900 : 0xB00)) / 0x20;
                if(ep < Endpoints)
                {
                    Endpoint((offset < 0xB00 ? ins : outs)[ep], offset & 0x1F, value);
                }
                return;
            }
            switch(offset)
            {
            case 0x008: gahbcfg = value; break;
            case 0x00C: gusbcfg = value; break;
            case 0x010:
                if((value & 1) != 0) { Core(); }                                                                      // CSRST
                if((value & 0x10) != 0) { arrived.Clear(); reading.Clear(); }                                          // RXFFLSH
                if((value & 0x20) != 0)                                                                                // TXFFLSH, TXFNUM: 16 is all
                {
                    foreach(var e in ins.Where(x => (value >> 6 & 0x1F) == 16 || x.Index == (value >> 6 & 0x1F))) { e.Fifo.Clear(); }
                }
                break;
            case 0x014: gintsts &= ~(value & 0xF030FC0A); break;
            case 0x018: gintmsk = value; if((value & Sof) != 0) { Frames(); } break;
            case 0x024: grxfsiz = value; break;
            case 0x028: fifos[0] = value; break;
            case 0x038: gccfg = value; Look(); break;
            case 0x800: dcfg = value; break;
            case 0x804:
                dctl = (value & ~0x78Cu) | (dctl & 0xC);
                if((value & 1u << 7) != 0) { dctl |= 1u << 2; gintsts |= 1u << 6; }                                    // SGINAK
                if((value & 1u << 8) != 0) { dctl &= ~(1u << 2); gintsts &= ~(1u << 6); }
                if((value & 1u << 9) != 0) { dctl |= 1u << 3; gintsts |= 1u << 7; }                                    // SGONAK
                if((value & 1u << 10) != 0) { dctl &= ~(1u << 3); gintsts &= ~(1u << 7); }
                Look();
                break;
            case 0x810: diepmsk = value; break;
            case 0x814: doepmsk = value; break;
            case 0x81C: daintmsk = value; break;
            case 0x834: diepempmsk = value; break;
            case 0xE00: pcgcctl = value & 3; break;
            default:
                if(offset >= 0x104 && offset < 0x104 + 4 * (Endpoints - 1)) { fifos[(offset - 0x100) / 4] = value; }
                break;
            }
            Update();
        }

        // --- the unit ---
        private void Endpoint(End e, long register, uint value)
        {
            if(register == 0x08)
            {
                e.Flags &= ~value;
            }
            else if(register == 0x10)
            {
                e.Transfer = value;
            }
            else if(register == 0x00)
            {
                var c = (value & ~(1u << 26 | 1u << 27 | 1u << 28 | 1u << 29 | 1u << 30 | 1u << 31 | Nak)) | (e.Control & (Nak | Enabled));
                if(e.Index == 0)
                {
                    c |= 1u << 15;                                 // USBAEP
                }
                if((value & 1u << 26) != 0) { c &= ~Nak; }
                if((value & 1u << 27) != 0) { c |= Nak; }
                if((value & 1u << 31) != 0) { c |= Enabled; }
                if((value & 1u << 30) != 0 && (c & Enabled) != 0)  // EPDIS
                {
                    c &= ~Enabled;
                    e.Flags |= 1u << 1;
                }
                e.Control = c;
                Kick();
            }
            Update();
        }

        private uint Interrupts(End e)
        {
            return e.Flags | (e.In && e.Fifo.Count == 0 ? 1u << 7 : 0);      // TXFE
        }

        private uint All()
        {
            uint all = 0;
            for(var n = 0; n < Endpoints; n++)
            {
                if((Interrupts(ins[n]) & (diepmsk & ~(1u << 7) | (diepempmsk >> n & 1) << 7)) != 0) { all |= 1u << n; }
                if((outs[n].Flags & doepmsk) != 0) { all |= 1u << 16 + n; }
            }
            return all;
        }

        private uint Status()
        {
            var all = All() & daintmsk;
            return gintsts | 1u << 5 | (arrived.Count > 0 ? 1u << 4 : 0) | ((all & 0xFFFF) != 0 ? 1u << 18 : 0) | ((all >> 16) != 0 ? 1u << 19 : 0);
        }

        private void Update()
        {
            IRQ.Set((gahbcfg & 1) != 0 && (Status() & gintmsk) != 0);
        }

        private int Depth(int fifo)
        {
            return (int)(fifos[fifo] >> 16);
        }

        private uint Pop()                                          // GRXSTSP: this entry's data is what the FIFO gives now
        {
            if(arrived.Count == 0)
            {
                return 0;
            }
            var a = arrived.Dequeue();
            reading.Clear();
            for(var i = 0; i < a.Data.Length; i += 4)
            {
                uint word = 0;
                for(var k = 0; k < 4 && i + k < a.Data.Length; k++) { word |= (uint)a.Data[i + k] << 8 * k; }
                reading.Enqueue(word);
            }
            if(a.Kind == Done) { outs[a.Endpoint].Flags |= 1; }               // XFRC
            if(a.Kind == SetupDone) { outs[0].Flags |= 1u << 3; }             // STUP
            Update();
            return a.Status;
        }

        private uint Pull()
        {
            return reading.Count > 0 ? reading.Dequeue() : 0;
        }

        private void Arrive(int endpoint, uint kind, byte[] data)
        {
            arrived.Enqueue(new Arrival { Endpoint = endpoint, Kind = kind, Data = data, Status = (uint)endpoint | (uint)data.Length << 4 | kind << 17 | (FrameNumber() & 0xF) << 21 });
            Update();
        }

        // What the computer's token finds: the packet, or null for a NAK.
        private byte[] TakeIn(int endpoint)
        {
            var e = ins[endpoint];
            if((e.Control & Enabled) == 0 || (e.Control & Nak) != 0 || (dctl & 4) != 0)
            {
                return null;
            }
            var left = (int)(e.Transfer & (endpoint == 0 ? 0x7Fu : 0x7FFFFu));
            var size = Math.Min(left, e.Packet);
            var number = (int)(e.Control >> 22 & 0xF);              // TXFNUM
            var fifo = ins[number < Endpoints ? number : 0].Fifo;
            if(fifo.Count < (size + 3) / 4)
            {
                e.Flags |= 1u << 4;                                 // ITTXFE
                Update();
                return null;
            }
            var data = new byte[size];
            for(var i = 0; i < size; i += 4)
            {
                var word = fifo.Dequeue();
                for(var k = 0; k < 4 && i + k < size; k++) { data[i + k] = (byte)(word >> 8 * k); }
            }
            var packets = Math.Max(0, (int)(e.Transfer >> 19 & 0x3FF) - 1);
            e.Transfer = (e.Transfer & ~0x1FFFFFFFu) | (uint)packets << 19 | (uint)(left - size);
            if(packets == 0)
            {
                e.Control &= ~Enabled;
                e.Flags |= 1;                                       // XFRC
            }
            Update();
            return data;
        }

        private bool GiveOut(int endpoint, byte[] data)
        {
            var e = outs[endpoint];
            if((e.Control & Enabled) == 0 || (e.Control & Nak) != 0 || (dctl & 8) != 0 || arrived.Sum(a => (a.Data.Length + 7) / 4) + (data.Length + 7) / 4 > (grxfsiz & 0xFFFF))
            {
                return false;
            }
            Arrive(endpoint, Data, data);
            var left = (int)(e.Transfer & (endpoint == 0 ? 0x7Fu : 0x7FFFFu));
            var packets = Math.Max(0, (int)(e.Transfer >> 19 & (endpoint == 0 ? 1u : 0x3FFu)) - 1);
            e.Transfer = (e.Transfer & 0xE0000000) | (uint)packets << 19 | (uint)Math.Max(0, left - data.Length);
            if(packets == 0 || data.Length < e.Packet)
            {
                e.Control = (e.Control & ~Enabled) | Nak;
                Arrive(endpoint, Done, new byte[0]);
            }
            return true;
        }

        private uint FrameNumber()
        {
            return suspended ? 0 : (uint)(machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds) & 0x3FFF;
        }

        private void Frames()
        {
            if(!frame.Enabled && stage > Stage.Seen)
            {
                Run(frame, 1000 - machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds % 1000);
            }
        }

        private void Frame()
        {
            frame.Enabled = false;
            if(stage > Stage.Seen && (gintmsk & Sof) != 0)
            {
                gintsts |= Sof;
                Update();
                Run(frame, 1000);
            }
        }

        // --- the computer ---
        private void Look()
        {
            var there = (gccfg & 1u << 16) != 0 && (dctl & 2) == 0;     // the PHY is on and D+ is pulled up (SDIS)
            if(!there)
            {
                stage = Stage.Away;
                control = null;
                return;
            }
            if(stage != Stage.Away || cable == 0)
            {
                return;
            }
            stage = Stage.Seen;
            Run(turn, 100000);                                          // a computer lets the plug settle (USB 2.0, 7.1.7.3)
        }

        private void Turn()
        {
            turn.Enabled = false;
            switch(stage)
            {
            case Stage.Away:
                return;
            case Stage.Seen:
                if(Lacking())
                {
                    return;
                }
                stage = Stage.Reset;
                suspended = false;
                this.Log(LogLevel.Info, "Simora: USB: the computer resets the bus");
                foreach(var e in ins.Concat(outs)) { e.Control &= ~(1u << 21); }
                gintsts |= 1u << 12;                                    // USBRST
                Update();
                Run(turn, 10000);
                return;
            case Stage.Reset:
                stage = Stage.Setup;
                gintsts |= 1u << 13;                                    // ENUMDNE
                Update();
                Frames();
                step = 0;
                port = null;
                open = false;
                Run(turn, 10000);
                return;
            }
            if(control == null)
            {
                Next();
            }
            if(control != null)
            {
                Talk();
                return;
            }
            if(stage == Stage.Ready && open)
            {
                Serial();
            }
        }

        private bool Lacking()
        {
            var clock = machine.GetPeripheralsOfType<SimoraClockTree>().FirstOrDefault()?.Usb ?? 0;
            var setup = machine.GetPeripheralsOfType<SimoraChipSetup>().FirstOrDefault();
            var missing = setup == null || pins == "" ? "" : setup.Missing(pins);
            if(missing != "")
            {
                this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", machine.GetLocalName(this), missing);
                return true;
            }
            if(clock != 0 && Math.Abs(clock - 48e6) > 48e6 * 0.0025)
            {
                this.Log(LogLevel.Warning, "chip setup: {0} lacks a clock of 48 MHz not {1:0} kHz", machine.GetLocalName(this), clock / 1e3);
                return true;
            }
            return false;
        }

        private void Next()                                             // the next request of the computer, if there is one
        {
            if(stage == Stage.Setup)
            {
                switch(step++)
                {
                case 0: Ask(0x80, 6, 0x0100, 0, 64); return;
                case 1: Ask(0x00, 5, 7, 0, 0); return;
                case 2: Ask(0x80, 6, 0x0100, 0, 18); return;
                case 3: Ask(0x80, 6, 0x0200, 0, 9); return;
                case 4: Ask(0x80, 6, 0x0200, 0, answer.Length > 3 ? answer[2] | answer[3] << 8 : 9); return;
                case 5: port = Find(answer); Ask(0x00, 9, answer.Length > 5 ? answer[5] : 1, 0, 0); return;
                case 6:
                    if(port == null)
                    {
                        this.Log(LogLevel.Warning, "Simora: USB: the computer found no serial port (CDC) in this device");
                        stage = Stage.Other;
                        return;
                    }
                    Ask(0x21, 0x20, 0, port[0], 7, new byte[] { 0x00, 0xC2, 0x01, 0x00, 0, 0, 8 });
                    return;
                default:
                    stage = Stage.Ready;
                    break;
                }
            }
            if(stage == Stage.Ready && open != (cable == 2))
            {
                open = cable == 2;
                Ask(0x21, 0x22, open ? 3 : 0, port[0], 0);
            }
        }

        // {interface of the control requests, bulk IN endpoint, bulk OUT endpoint} of the first serial port in the descriptors.
        private static int[] Find(byte[] d)
        {
            int comm = -1, here = -1, kind = -1, into = -1, from = -1;
            for(var i = 0; i + 1 < d.Length && d[i] > 1; i += d[i])
            {
                if(d[i + 1] == 4 && i + 5 < d.Length)
                {
                    here = d[i + 2];
                    kind = d[i + 5];
                    comm = kind == 2 && comm < 0 ? here : comm;
                }
                else if(d[i + 1] == 5 && kind == 10 && i + 3 < d.Length && (d[i + 3] & 3) == 2)
                {
                    if((d[i + 2] & 0x80) != 0) { into = into < 0 ? d[i + 2] & 0xF : into; } else { from = from < 0 ? d[i + 2] : from; }
                }
            }
            return comm >= 0 && into > 0 && from > 0 && into < Endpoints && from < Endpoints ? new[] { comm, into, from } : null;
        }

        private void Ask(int type, int request, int value, int index, int length, byte[] data = null)
        {
            control = new byte[] { (byte)type, (byte)request, (byte)value, (byte)(value >> 8), (byte)index, 0, (byte)length, (byte)(length >> 8) };
            give = data;
            answer = (type & 0x80) != 0 ? new byte[0] : answer;
            phase = 0;
            tries = 0;
        }

        private void Talk()
        {
            if(phase == 0)
            {
                ins[0].Control &= ~(1u << 21);                          // a SETUP ends the STALL
                outs[0].Control &= ~(1u << 21);
                Arrive(0, SetupData, control);
                Arrive(0, SetupDone, new byte[0]);
                phase = 1;
                Run(turn, 60);
                return;
            }
            var reads = (control[0] & 0x80) != 0;
            var asksIn = phase == 1 ? reads || give == null : !reads;  // the direction of this token: a STALL counts only there (ST's library stalls IN after the data)
            if(((asksIn ? ins : outs)[0].Control & 1u << 21) != 0 || ++tries > 20000)
            {
                this.Log(LogLevel.Warning, "Simora: USB: the device {0} the request {1}", tries > 20000 ? "does not answer" : "refuses (STALL)", BitConverter.ToString(control).Replace("-", " "));
                if(tries > 20000 || stage == Stage.Setup && step < 7)
                {
                    stage = Stage.Other;
                }
                control = null;
                Run(turn, 50);
                return;
            }
            var done = false;
            if(phase == 1 && reads)
            {
                var part = TakeIn(0);
                if(part != null)
                {
                    answer = answer.Concat(part).ToArray();
                    phase = part.Length < ins[0].Packet || answer.Length >= (control[6] | control[7] << 8) ? 2 : 1;
                }
            }
            else if(phase == 1 && give != null)
            {
                phase = GiveOut(0, give) ? 2 : 1;
            }
            else
            {
                done = reads ? GiveOut(0, new byte[0]) : TakeIn(0) != null;
            }
            if(done)
            {
                tries = 0;
                control = null;
            }
            Run(turn, 50);
        }

        private void Serial()
        {
            var us = 0.0;
            var part = TakeIn(port[1]);
            if(part != null)
            {
                us += 10 + part.Length * 0.67;
                foreach(var b in part) { CharReceived?.Invoke(b); }
            }
            if(typed.Count > 0)
            {
                var some = typed.Take(Math.Min(typed.Count, outs[port[2]].Packet)).ToArray();
                if(GiveOut(port[2], some))
                {
                    us += 10 + some.Length * 0.67;
                    for(var i = 0; i < some.Length; i++) { typed.Dequeue(); }
                }
            }
            if(us > 0)
            {
                Run(turn, us);
            }
        }

        private void Kick()
        {
            if(stage >= Stage.Ready && !turn.Enabled)
            {
                Run(turn, 50);
            }
        }

        private void Run(LimitTimer timer, double us)
        {
            timer.Enabled = false;
            timer.Limit = Math.Max(1, (ulong)Math.Round(us * 48));
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 48000000, this, name, 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private void Core()
        {
            gahbcfg = gintmsk = gintsts = dctl = dcfg = diepmsk = doepmsk = daintmsk = diepempmsk = pcgcctl = 0;
            gusbcfg = 0x1440;
            grxfsiz = 0x140;
            for(var n = 0; n < Endpoints; n++)
            {
                fifos[n] = n == 0 ? 0x00400140u : 0x02000200u;
                ins[n] = new End { Index = n, In = true };
                outs[n] = new End { Index = n };
            }
            arrived.Clear();
            reading.Clear();
        }

        private void Clear()
        {
            foreach(var timer in new[] { turn, frame })
            {
                timer.Reset();
                timer.EventEnabled = true;
            }
            Core();
            gccfg = 0;
            stage = Stage.Away;
            suspended = true;
            control = null;
            answer = new byte[0];
            port = null;
            open = false;
            typed.Clear();
            IRQ.Unset();
        }

        private class End
        {
            public int Index;
            public bool In;
            public uint Control, Flags, Transfer;
            public Queue<uint> Fifo = new Queue<uint>();
            public int Packet { get { return Index == 0 ? 64 >> (int)(Control & 3) : Math.Max(1, (int)(Control & 0x7FF)); } }
        }

        private class Arrival
        {
            public int Endpoint;
            public uint Kind, Status;
            public byte[] Data;
        }

        private enum Stage { Away, Other, Seen, Reset, Setup, Ready }

        private const int Endpoints = 6;
        private const uint Data = 2, Done = 3, SetupDone = 4, SetupData = 6;
        private const uint Nak = 1u << 17, Enabled = 1u << 31, Sof = 1u << 3, Suspend = 1u << 11;

        private readonly IMachine machine;
        private readonly LimitTimer turn, frame;
        private readonly End[] ins = new End[Endpoints], outs = new End[Endpoints];
        private readonly uint[] fifos = new uint[Endpoints];
        private readonly Queue<Arrival> arrived = new Queue<Arrival>();
        private readonly Queue<uint> reading = new Queue<uint>();
        private readonly Queue<byte> typed = new Queue<byte>();
        private uint gahbcfg, gusbcfg, gintsts, gintmsk, grxfsiz, gccfg, dcfg, dctl, diepmsk, doepmsk, daintmsk, diepempmsk, pcgcctl;
        private Stage stage;
        private int cable = 2, step, phase, tries;
        private int[] port;
        private bool open, suspended;
        private byte[] control, give, answer;
        private string pins = "";
    }
}
