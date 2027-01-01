// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the USB OTG full-speed unit of the STM32F4 and L4 as a device (RM0383 22, RM0351 47); UsbComputer.cs is at the other end of the cable. Renode has no such unit:
// a firmware with its Serial on USB stopped in the error handler of its clock or USB setup.
//   usb: UART.SimoraStm32Otg @ sysbus 0x50000000 { core: 0x4F54310A }       IRQ -> nvic@67
// core: the release in GSNPSID: 2.81a (F401, F405, F411: four endpoints a direction), 3.20a (F446, taken as the F412's) or 3.10a (L476), six.
// Not modelled: host mode, VBUS sensing, DMA (the HS unit has it), isochronous transfers, suspend's clock gating and remote wake-up, battery charging, LPM.
using System;
using System.Collections.Generic;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.UART
{
    public class SimoraStm32Otg : SimoraUsbComputer, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32Otg(IMachine machine, uint core = 0x4F54281A) : base(machine)
        {
            this.core = core;
            count = core == 0x4F54281A ? 4 : 6;
            IRQ = new GPIO();
            Clear();
        }

        public long Size { get { return 0x20000; } }
        public GPIO IRQ { get; private set; }
        public override void Reset()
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
                var e = ep < count ? (offset < 0xB00 ? ins : outs)[ep] : null;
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
            case 0x03C: return count == 4 ? 0x00001200u : 0x00002000;             // CID after a reset (RM0383 22.16.2, RM0351 47.15.14)
            case 0x040: return core;                                              // GSNPSID and GHWCFG2 to 4, not in the manuals: as TinyUSB's dwc2_info.md lists them
            case 0x048: return count == 4 ? 0x229DCD20u : 0x229ED520u;
            case 0x04C: return count == 4 ? 0x020001E8u : 0x0200D1E8;
            case 0x050: return count == 4 ? 0x0FF08030u : 0x17F08030;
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
                if(n < count)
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
                if(ep < count)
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
            case 0x018: gintmsk = value; Frames(); break;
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
            for(var n = 0; n < count; n++)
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

        protected override byte[] TakeIn(int endpoint)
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

        protected override bool GiveOut(int endpoint, byte[] data)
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

        protected override bool Attached { get { return (gccfg & 1u << 16) != 0 && (dctl & 2) == 0; } }     // PWRDWN and not SDIS
        protected override bool WantsFrames { get { return (gintmsk & Sof) != 0; } }
        protected override void StartOfFrame() { Raise(Sof); }
        protected override void BusSilent() { Raise(Suspend); }
        protected override void BusReady() { Raise(1u << 13); }                   // ENUMDNE
        protected override bool Stalled(bool asksIn) { return ((asksIn ? ins : outs)[0].Control & 1u << 21) != 0; }

        protected override void BusReset()
        {
            foreach(var e in ins.Concat(outs)) { e.Control &= ~(1u << 21); }
            Raise(1u << 12);                                                     // USBRST
        }

        protected override bool Setup(byte[] request)
        {
            ins[0].Control &= ~(1u << 21);                                       // a SETUP ends the STALL
            outs[0].Control &= ~(1u << 21);
            Arrive(0, SetupData, request);
            Arrive(0, SetupDone, new byte[0]);
            return true;
        }

        private void Raise(uint flag)
        {
            gintsts |= flag;
            Update();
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
            Forget();
            Core();
            gccfg = 0;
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

        private const int Endpoints = 6;
        private readonly int count;
        private readonly uint core;
        private const uint Data = 2, Done = 3, SetupDone = 4, SetupData = 6;
        private const uint Nak = 1u << 17, Enabled = 1u << 31, Sof = 1u << 3, Suspend = 1u << 11;

        private readonly End[] ins = new End[Endpoints], outs = new End[Endpoints];
        private readonly uint[] fifos = new uint[Endpoints];
        private readonly Queue<Arrival> arrived = new Queue<Arrival>();
        private readonly Queue<uint> reading = new Queue<uint>();
        private uint gahbcfg, gusbcfg, gintsts, gintmsk, grxfsiz, gccfg, dcfg, dctl, diepmsk, doepmsk, daintmsk, diepempmsk, pcgcctl;
    }
}
