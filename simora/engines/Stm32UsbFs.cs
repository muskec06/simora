// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the USB full-speed device unit with a packet memory: STM32F1 (RM0008 23), L4x2 (RM0394 45), G4 (RM0440 45), and as the device side of the G0B1's and C071's
// dual-role unit (RM0444 37). UsbComputer.cs is at the other end of the cable.
//   usb: UART.SimoraStm32UsbFs @ sysbus 0x40005C00 { ram: 0x40006000; stride: 2 }       IRQ -> nvic@20
// ram: the packet memory, a MappedMemory of the platform; stride: bytes of the bus for a byte pair of the memory, in pairs: 2 on the F1 (16 bits in every word), 1 else.
// pullUp: false on the F1, whose board has the resistor at D+ (or a pin that switches it): there the device is seen as soon as the unit is on.
// Endpoint registers: a written 1 toggles STAT and DTOG, a written 0 clears CTR. A bulk OUT endpoint with EP_KIND has two buffers: DTOG_RX says which one the next packet
// takes, SW_BUF (DTOG_TX) which one the firmware holds; when they meet after a packet the next one waits.
// Not modelled: double buffers of an IN endpoint, isochronous transfers, the high-priority interrupt (the low one gives every event), remote wake-up, LPM, charger detection,
// host mode, ESOF and errors.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.UART
{
    public class SimoraStm32UsbFs : SimoraUsbComputer, IDoubleWordPeripheral, IWordPeripheral, IKnownSize
    {
        public SimoraStm32UsbFs(IMachine machine, ulong ram, int stride = 1, bool pullUp = true) : base(machine)
        {
            this.ram = ram;
            this.stride = stride;
            this.pullUp = pullUp;
            IRQ = new GPIO();
            Reset();
        }

        public long Size { get { return 0x400; } }
        public GPIO IRQ { get; private set; }

        public override void Reset()
        {
            Forget();
            Array.Clear(ep, 0, Count);
            Array.Clear(blocked, 0, Count);
            cntr = 3;                                               // FRES and PDWN
            istr = btable = daddr = bcdr = 0;
            IRQ.Unset();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset < 4 * Count)
            {
                return ep[offset / 4];
            }
            switch(offset)
            {
            case 0x40: return cntr;
            case 0x44: return Status();
            case 0x48: return FrameNumber() & 0x7FF | (suspended ? 0xC000u : 0x8000u);     // D+ high, D- low: idle; LCK is not told
            case 0x4C: return daddr;
            case 0x50: return btable;
            case 0x58: return bcdr;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 4 * Count)
            {
                Endpoint((int)(offset / 4), value);
                return;
            }
            switch(offset)
            {
            case 0x40:
                cntr = value;
                if((value & 1) != 0) { Array.Clear(ep, 0, Count); istr |= (value & ResetFlag) != 0 && (value & 2) == 0 ? ResetFlag : 0; }      // FRES: as a bus reset
                Frames();
                Look();
                break;
            case 0x44: istr &= value; break;
            case 0x4C: daddr = value & 0xFF; break;
            case 0x50: btable = value & 0xFFF8; break;
            case 0x58: bcdr = value; Look(); break;
            }
            Update();
        }

        public ushort ReadWord(long offset) { return (ushort)((offset & 2) != 0 ? ReadDoubleWord(offset & ~3L) >> 16 : ReadDoubleWord(offset)); }

        public void WriteWord(long offset, ushort value)
        {
            if((offset & 2) == 0) { WriteDoubleWord(offset, value); }
        }

        protected override bool Attached { get { return (cntr & 3) == 0 && (!pullUp || (bcdr & 0x8000) != 0); } }      // DPPU
        protected override bool WantsFrames { get { return (cntr & Sof) != 0; } }
        protected override void StartOfFrame() { Raise(Sof); }
        protected override void BusSilent() { Raise(Suspend); }
        protected override void BusReady() { }

        protected override void BusReset()
        {
            for(var n = 0; n < Count; n++) { ep[n] = 0; blocked[n] = false; }
            daddr = 0;
            Raise(ResetFlag | ((cntr & 8) != 0 ? WakeUp : 0));      // FSUSP: the bus wakes the unit first
        }

        protected override bool Stalled(bool asksIn) { return (ep[0] >> (asksIn ? 4 : 12) & 3) == 1; }

        protected override bool Setup(byte[] request)
        {
            if((daddr & 0x80) == 0 || (ep[0] >> 12 & 3) == 0)       // EF; STAT_RX disabled
            {
                return false;
            }
            Fill(0, 4, request);
            ep[0] = (ep[0] & ~0x3030u) | 0x2020 | 0x4040 | 1u << 11 | 1u << 15;                  // both directions NAK and DATA1, SETUP, CTR_RX
            Update();
            return true;
        }

        protected override byte[] TakeIn(int endpoint)
        {
            var n = Register(endpoint);
            if(n < 0 || (ep[n] >> 4 & 3) != 3)
            {
                return null;
            }
            var data = new byte[Pair(btable + 8 * n + 2) & 0x3FF];
            var from = Pair(btable + 8 * n);
            for(var i = 0; i < data.Length; i++) { data[i] = (byte)(Pair(from + i & ~1) >> 8 * (from + i & 1)); }
            ep[n] = ((ep[n] & ~0x30u) | 0x20 | 1u << 7) ^ 0x40;
            Update();
            return data;
        }

        protected override bool GiveOut(int endpoint, byte[] data)
        {
            var n = Register(endpoint);
            if(n < 0 || (ep[n] >> 12 & 3) != 3 || blocked[n])
            {
                return false;
            }
            var two = (ep[n] & 0x700) == 0x100;                     // bulk with EP_KIND: two buffers
            if(!Fill(n, two && (ep[n] & 0x4000) == 0 ? 0 : 4, data))
            {
                return false;
            }
            ep[n] = ((ep[n] & ~(1u << 11)) | 1u << 15) ^ 0x4000;
            if(two)
            {
                blocked[n] = (ep[n] >> 14 & 1) == (ep[n] >> 6 & 1);
            }
            else
            {
                ep[n] = (ep[n] & ~0x3000u) | 0x2000;
            }
            Update();
            return true;
        }

        private void Endpoint(int n, uint value)
        {
            var old = ep[n];
            ep[n] = (old & 0x7870u ^ value & 0x7070u) & 0x7870u     // SETUP is read only, STAT and DTOG toggle
                | old & value & 0x8080u                              // CTR: a written 0 clears it
                | value & 0x070Fu;
            if(((old ^ ep[n]) & 0x40) != 0) { blocked[n] = false; }  // SW_BUF: the firmware gave its buffer back
            if((ep[n] >> 12 & 3) == 0) { blocked[n] = false; }
            Kick();
            Update();
        }

        private int Register(int endpoint)
        {
            for(var n = 0; n < Count; n++)
            {
                if((ep[n] & 0xF) == endpoint && (ep[n] & 0x3030) != 0) { return n; }
            }
            return -1;
        }

        private bool Fill(int n, int buffer, byte[] data)           // buffer: 4 the receive entry of the table, 0 the transmit entry, which a second buffer uses
        {
            var at = btable + 8 * n + buffer;
            var count = Pair(at + 2);
            var room = (count >> 10 & 0x1F) * ((count & 0x8000) != 0 ? 32 : 2) + ((count & 0x8000) != 0 ? 32 : 0);
            if(data.Length > room)
            {
                this.Log(LogLevel.Warning, "Simora: USB: a packet of {0} bytes for endpoint {1}, whose buffer has {2}", data.Length, n, room);
                return false;
            }
            var to = Pair(at);
            for(var i = 0; i < data.Length; i += 2) { Pair(to + i, data[i] | (i + 1 < data.Length ? data[i + 1] << 8 : 0)); }
            Pair(at + 2, count & 0xFC00 | data.Length);
            return true;
        }

        private int Pair(long at) { return machine.SystemBus.ReadWord(ram + (ulong)(at * stride)); }
        private void Pair(long at, int value) { machine.SystemBus.WriteWord(ram + (ulong)(at * stride), (ushort)value); }

        private uint Status()
        {
            for(uint n = 0; n < Count; n++)
            {
                if((ep[n] & 0x8080) != 0) { return istr | 1u << 15 | ((ep[n] & 0x8000) != 0 ? 1u << 4 : 0) | n; }
            }
            return istr;
        }

        private void Raise(uint flag)
        {
            istr |= flag;
            Update();
        }

        private void Update() { IRQ.Set((Status() & cntr & 0xFF00) != 0); }

        private const int Count = 8;
        private const uint Sof = 1u << 9, ResetFlag = 1u << 10, Suspend = 1u << 11, WakeUp = 1u << 12;
        private readonly uint[] ep = new uint[Count];
        private readonly bool[] blocked = new bool[Count];
        private readonly ulong ram;
        private readonly int stride;
        private readonly bool pullUp;
        private uint cntr, istr, btable, daddr, bcdr;
    }

    // SYSCFG_ITLINE8 of the G0B1 (RM0444 8.1.19): which unit holds the interrupt line that USB shares with UCPD1 and 2. ST's handler leaves when it does not say USB.
    public class SimoraStm32UsbLine : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32UsbLine(IMachine machine, SimoraStm32UsbFs usb) { this.usb = usb; }

        public long Size { get { return 4; } }
        public uint ReadDoubleWord(long offset) { return usb.IRQ.IsSet ? 4u : 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Reset() { }

        private readonly SimoraStm32UsbFs usb;
    }
}
