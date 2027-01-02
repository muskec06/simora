// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the eDMA of the i.MX RT1064 (32 channels) and the multiplexer that gives each channel its request. Renode has only address tags for them.
// Registers and bits: NXP's device headers (PERI_DMA.h and PERI_DMAMUX.h of the MCUXpresso SDK). renode.py adds
//   edma: DMA.SimoraImxrtEdma @ sysbus 0x400E8000
//       [0-15] -> nvic@[0-15]       channels n and n + 16
//       16 -> nvic@16               errors
//   dmamux: DMA.SimoraImxrtDmaMux @ sysbus 0x400EC000
//       dma: edma
// and connects the units' requests to dmamux@<source>. A request is a level: while it stands, its channel runs one minor loop (NBYTES) after the other, the channel
// of the highest priority first. A major loop ends with DONE, its interrupt, SLAST and DLASTSGA, the next descriptor (ESG) and the link to another channel.
// A request that no channel has as its source for 10 ms is told once ("chip setup: dmamux lacks a channel for source 2").
// A transfer takes no time here. Not modelled, and told: minor loop offsets (EMLM), the periodic triggers of channels 0 to 3. Preemption, bandwidth control and cancel have no effect.
using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.DMA
{
    public class SimoraImxrtEdma : IBytePeripheral, IWordPeripheral, IDoubleWordPeripheral, IKnownSize, INumberedGPIOOutput
    {
        public SimoraImxrtEdma(IMachine machine)
        {
            this.machine = machine;
            var lines = new Dictionary<int, IGPIO>();
            for(var i = 0; i < 17; i++) { lines[i] = new GPIO(); }
            Connections = lines;
            Reset();
        }

        public long Size { get { return 0x4000; } }
        public IReadOnlyDictionary<int, IGPIO> Connections { get; private set; }

        public void Reset()
        {
            control = status = requests = errorInterrupts = interrupts = errors = stop = 0;
            Array.Clear(tcd, 0, tcd.Length);
            for(var n = 0; n < Channels; n++) { priority[n] = (byte)(n & 0xF | n >> 4 << 4); }
            busy = false;
            Lines();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x1000) { return offset < 0x1400 ? BitConverter.ToUInt32(tcd, (int)offset - 0x1000) : 0; }
            if(offset >= 0x100 && offset < 0x120) { return BitConverter.ToUInt32(new[] { Priority(offset), Priority(offset + 1), Priority(offset + 2), Priority(offset + 3) }, 0); }
            switch(offset)
            {
            case 0x00: return control;
            case 0x04: return status;
            case 0x0C: return requests;
            case 0x14: return errorInterrupts;
            case 0x24: return interrupts;
            case 0x2C: return errors;
            case 0x34: return Mux == null ? 0 : Mux.Standing();
            case 0x44: return stop;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x18 && offset < 0x20 || offset >= 0x100)
            {
                Write(offset, BitConverter.GetBytes(value));
                return;
            }
            switch(offset)
            {
            case 0x00: control = value & 0x7FFFFFFF & ~0x30000u; break;
            case 0x0C: requests = value; break;
            case 0x14: errorInterrupts = value; break;
            case 0x24: interrupts &= ~value; break;
            case 0x2C: errors &= ~value; break;
            case 0x44: stop = value; break;
            }
            Lines();
            Pump();
        }

        public ushort ReadWord(long offset) { return (ushort)(ReadDoubleWord(offset & ~3L) >> (int)(offset & 2) * 8); }
        public byte ReadByte(long offset) { return (byte)(ReadDoubleWord(offset & ~3L) >> (int)(offset & 3) * 8); }
        public void WriteWord(long offset, ushort value) { Write(offset, BitConverter.GetBytes(value)); }
        public void WriteByte(long offset, byte value) { Write(offset, new[] { value }); }

        public SimoraImxrtDmaMux Mux { get; set; }

        public void Pump()                           // a request or a START: every channel that can go on goes on
        {
            if(busy) { return; }
            busy = true;
            try
            {
                for(var loops = 0;; loops++)
                {
                    var n = Next();
                    if(n < 0) { break; }
                    if(loops == MostLoops)
                    {
                        this.Log(LogLevel.Error, "Simora: the request of eDMA channel {0} never ends: the channel is stopped", n);
                        requests &= ~(1u << n);
                        break;
                    }
                    Minor(n);
                }
            }
            finally { busy = false; }
            Lines();
        }

        private void Write(long offset, byte[] bytes)
        {
            if(offset >= 0x1000)
            {
                var at = (int)offset - 0x1000;
                for(var i = 0; i < bytes.Length && at + i < tcd.Length; i++)
                {
                    if((at + i & 0x1F) == 0x1C) { bytes[i] = (byte)(bytes[i] & 0x3F | bytes[i] & tcd[at + i] & 0x80); }   // ACTIVE is read only, DONE can only be cleared
                    tcd[at + i] = bytes[i];
                }
            }
            else if(offset >= 0x100)
            {
                for(var i = 0; i < bytes.Length && offset + i < 0x120; i++) { priority[(offset + i - 0x100) ^ 3] = bytes[i]; }
            }
            else if(offset >= 0x18 && offset < 0x20)
            {
                for(var i = 0; i < bytes.Length; i++) { Command(offset + i, bytes[i]); }
            }
            else
            {
                this.Log(LogLevel.Warning, "Simora: a write of {0} bits to eDMA register 0x{1:X} is not taken", bytes.Length * 8, offset);
            }
            Lines();
            Pump();
        }

        private void Command(long offset, byte value)
        {
            if((value & 0x80) != 0) { return; }                                               // NOP
            var which = (value & 0x40) != 0 ? 0xFFFFFFFF : 1u << (value & 0x1F);
            switch(offset)
            {
            case 0x18: errorInterrupts &= ~which; break;
            case 0x19: errorInterrupts |= which; break;
            case 0x1A: requests &= ~which; break;
            case 0x1B: requests |= which; break;
            case 0x1C: Each(which, n => tcd[n * 32 + 0x1C] &= 0x7F); break;
            case 0x1D: Each(which, n => tcd[n * 32 + 0x1C] |= 1); break;
            case 0x1E: errors &= ~which; break;
            case 0x1F: interrupts &= ~which; break;
            }
        }

        private static void Each(uint which, Action<int> what)
        {
            for(var n = 0; n < Channels; n++) { if((which >> n & 1) != 0) { what(n); } }
        }

        private byte Priority(long offset) { return priority[(offset - 0x100) ^ 3]; }

        private int Next()
        {
            if((control & 0x20) != 0) { return -1; }                                          // HALT
            var best = -1;
            var asked = requests & (Mux == null ? 0 : Mux.Standing());
            for(var n = 0; n < Channels; n++)
            {
                if((asked >> n & 1) == 0 && (tcd[n * 32 + 0x1C] & 1) == 0) { continue; }
                if(best < 0 || Rank(n) > Rank(best)) { best = n; }
            }
            return best;
        }

        private int Rank(int n) { return ((int)(control >> (n < 16 ? 8 : 10) & 1) << 4 | priority[n] & 0xF) * 32 + n; }

        private void Minor(int n)
        {
            var at = n * 32;
            tcd[at + 0x1C] &= 0x7E;                                                           // START and DONE
            var attr = Half(at + 6);
            int from = Width(attr >> 8 & 7), to = Width(attr & 7);
            uint count = Word(at + 8), source = Word(at), dest = Word(at + 0x10);
            if((control & 0x80) != 0)
            {
                if((count & 0xC0000000) != 0) { this.Log(LogLevel.Error, "Simora: the minor loop offset of eDMA channel {0} is not modelled", n); count &= 0x3FF; }
                else { count &= 0x3FFFFFFF; }
            }
            int citer = Half(at + 0x16), biter = Half(at + 0x1E);
            var linked = (citer & 0x8000) != 0;
            var left = citer & (linked ? 0x1FF : 0x7FFF);
            short soff = (short)Half(at + 4), doff = (short)Half(at + 0x14);
            var wrong = (from == 0 || source % from != 0 ? 0x80u : 0) | (from == 0 || soff % from != 0 ? 0x40u : 0) | (to == 0 || dest % to != 0 ? 0x20u : 0) | (to == 0 || doff % to != 0 ? 0x10u : 0);
            if(wrong == 0 && (count == 0 || count % from != 0 || count % to != 0 || left == 0 || ((citer ^ biter) & 0x8000) != 0)) { wrong = 8; }
            if(wrong != 0) { Fail(n, wrong); return; }

            var bytes = new Queue<byte>();
            for(uint read = 0, written = 0; written < count;)
            {
                while(bytes.Count < to)
                {
                    foreach(var b in Fetch(source, from)) { bytes.Enqueue(b); }
                    source = Step(source, soff, attr >> 11 & 0x1F);
                    read += (uint)from;
                }
                var out_ = new byte[to];
                for(var i = 0; i < to; i++) { out_[i] = bytes.Dequeue(); }
                Put(dest, out_);
                dest = Step(dest, doff, attr >> 3 & 0x1F);
                written += (uint)to;
            }

            left--;
            var csr = Half(at + 0x1C);
            var length = biter & (linked ? 0x1FF : 0x7FFF);
            if(left > 0)
            {
                Set(at, source);
                Set(at + 0x10, dest);
                Set(at + 0x16, (ushort)(citer & ~(linked ? 0x1FF : 0x7FFF) | left));
                if((csr & 4) != 0 && left == length / 2) { interrupts |= 1u << n; }
                if(linked) { tcd[(citer >> 9 & 0x1F) * 32 + 0x1C] |= 1; }
                return;
            }
            Set(at, source + Word(at + 0x0C));
            Set(at + 0x16, (ushort)biter);
            if((csr & 0x10) != 0)                                                             // the next descriptor, from memory
            {
                var next = Word(at + 0x18);
                if(next % 32 != 0) { Fail(n, 4); return; }
                var fresh = machine.SystemBus.ReadBytes(next, 32);
                Array.Copy(fresh, 0, tcd, at, 32);
                tcd[at + 0x1C] &= 0xBF;
            }
            else
            {
                Set(at + 0x10, dest + Word(at + 0x18));
                tcd[at + 0x1C] |= 0x80;
            }
            if((csr & 2) != 0) { interrupts |= 1u << n; }
            if((csr & 8) != 0) { requests &= ~(1u << n); }
            if((csr & 0x20) != 0) { tcd[(csr >> 8 & 0x1F) * 32 + 0x1C] |= 1; }
        }

        private void Fail(int n, uint what)
        {
            errors |= 1u << n;
            status = 0x80000000 | (uint)n << 8 | what;
            if((control & 0x10) != 0) { control |= 0x20; }                                    // HOE
            else { requests &= ~(1u << n); }                                                  // the same fault for ever otherwise
            this.Log(LogLevel.Warning, "Simora: eDMA channel {0} stops with an error, ES 0x{1:X}: {2}", n, status,
                what == 8 ? "NBYTES, CITER and BITER do not fit together" : what == 4 ? "the next descriptor is not on a 32-byte boundary" : "an address or its step does not fit the width");
        }

        private byte[] Fetch(uint address, int width)
        {
            switch(width)
            {
            case 1: return new[] { machine.SystemBus.ReadByte(address) };
            case 2: return BitConverter.GetBytes(machine.SystemBus.ReadWord(address));
            case 4: return BitConverter.GetBytes(machine.SystemBus.ReadDoubleWord(address));
            default: return machine.SystemBus.ReadBytes(address, width);
            }
        }

        private void Put(uint address, byte[] bytes)
        {
            switch(bytes.Length)
            {
            case 1: machine.SystemBus.WriteByte(address, bytes[0]); break;
            case 2: machine.SystemBus.WriteWord(address, BitConverter.ToUInt16(bytes, 0)); break;
            case 4: machine.SystemBus.WriteDoubleWord(address, BitConverter.ToUInt32(bytes, 0)); break;
            default: machine.SystemBus.WriteBytes(bytes, address); break;
            }
        }

        private static uint Step(uint address, short by, int modulo)                          // SMOD, DMOD: the address keeps its upper bits
        {
            var next = address + (uint)by;
            if(modulo == 0) { return next; }
            var kept = ~((1u << modulo) - 1);
            return address & kept | next & ~kept;
        }

        private static int Width(int code) { return code <= 3 ? 1 << code : code == 5 ? 32 : 0; }
        private uint Word(int at) { return BitConverter.ToUInt32(tcd, at); }
        private ushort Half(int at) { return BitConverter.ToUInt16(tcd, at); }
        private void Set(int at, uint value) { BitConverter.GetBytes(value).CopyTo(tcd, at); }
        private void Set(int at, ushort value) { BitConverter.GetBytes(value).CopyTo(tcd, at); }

        private void Lines()
        {
            for(var i = 0; i < 16; i++) { Connections[i].Set((interrupts >> i & 0x10001) != 0); }
            Connections[16].Set((errors & errorInterrupts) != 0);
        }

        private const int Channels = 32, MostLoops = 1000000;
        private readonly IMachine machine;
        private readonly byte[] tcd = new byte[Channels * 32], priority = new byte[Channels];
        private uint control, status, requests, errorInterrupts, interrupts, errors, stop;
        private bool busy;
    }

    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class SimoraImxrtDmaMux : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        public SimoraImxrtDmaMux(IMachine machine, SimoraImxrtEdma dma)
        {
            this.dma = dma;
            dma.Mux = this;
            look = new LimitTimer(machine.ClockSource, 1000, this, "simora-dmamux-look", 10, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            look.LimitReached += Look;
        }

        public long Size { get { return 0x4000; } }

        public void Reset()                          // the units' lines fall with their own resets
        {
            Array.Clear(config, 0, config.Length);
            look.Reset();
            look.EventEnabled = true;
        }

        public uint ReadDoubleWord(long offset) { return offset < 0x80 ? config[offset / 4] : 0; }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x80) { return; }
            config[offset / 4] = value & 0xE000007F;
            if((value & 0xC0000000) == 0xC0000000) { this.Log(LogLevel.Error, "Simora: the periodic trigger of DMAMUX channel {0} is not modelled", offset / 4); }
            dma.Pump();
        }

        public void OnGPIO(int source, bool level)
        {
            lines[source] = level;
            if(!level) { return; }
            dma.Pump();
            if(lines[source] && !Routed(source) && !told[source] && !look.Enabled) { look.ResetValue(); look.Enabled = true; }
        }

        public uint Standing()                       // the channels whose request stands now
        {
            var all = 0u;
            for(var n = 0; n < 32; n++)
            {
                if(config[n] >> 31 != 0 && ((config[n] & 1u << 29) != 0 || lines[config[n] & 0x7F])) { all |= 1u << n; }
            }
            return all;
        }

        private bool Routed(int source) { return Array.Exists(config, c => c >> 31 != 0 && (c & 0x7F) == source); }

        private void Look()
        {
            look.Enabled = false;
            for(var s = 0; s < lines.Length; s++)
            {
                if(!lines[s] || told[s] || Routed(s)) { continue; }
                told[s] = true;
                this.Log(LogLevel.Warning, "chip setup: dmamux lacks a channel for source {0}", s);
            }
        }

        private readonly SimoraImxrtEdma dma;
        private readonly LimitTimer look;
        private readonly uint[] config = new uint[32];
        private readonly bool[] lines = new bool[128], told = new bool[128];
    }
}
