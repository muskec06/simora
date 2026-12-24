// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the FDCAN of the STM32G4 (RM0440 chapter 44) for Renode, classic frames only. It implements ICAN, so CanBridge.cs can attach it to
// the runner's CAN service. The generated platform has, for each instance, with the message RAM as plain memory:
//   can1: CAN.SimoraStm32Fdcan @ sysbus 0x40006400
//       ram: 0x4000A400        (212 words an instance, fixed layout)
//       rcc: 0x40021000
//       IT0 -> nvic@21
//       IT1 -> nvic@22
//
// Modelled: INIT and CCE with the registers they protect (NBTP, RXGFC, XIDAM, TXBC and others); INIT stays set while the kernel clock that
// CCIPR.FDCANSEL picks is off (HSE after a reset); the 28 standard and 8 extended filters (range, dual, mask) and what RXGFC does with the
// rest; both receive FIFOs of 3 (full: the new frame is lost, or the oldest with FxOM) with their status, acknowledge and interrupts; the
// three transmit buffers: a frame goes out at its request and is acknowledged at once (TXBTO, TC). IR, IE, ILS, ILE as on the chip.
// Not modelled: CAN FD frames (a request for one is logged), bit timing, arbitration, errors and bus-off, transmit events, time stamps, the
// clock divider, test modes.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.CAN;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.CAN
{
    public class SimoraStm32Fdcan : IDoubleWordPeripheral, IKnownSize, ICAN
    {
        public SimoraStm32Fdcan(IMachine machine, ulong ram, ulong rcc)
        {
            this.machine = machine;
            this.ram = ram;
            this.rcc = rcc;
            IT0 = new GPIO();
            IT1 = new GPIO();
            Reset();
        }

        public GPIO IT0 { get; }
        public GPIO IT1 { get; }
        public long Size => 0x400;
        public event Action<CANMessageFrame> FrameSent;

        public void Reset()
        {
            Array.Clear(regs, 0, regs.Length);
            Array.Clear(level, 0, 2);
            Array.Clear(get, 0, 2);
            regs[Cccr / 4] = 1;                  // INIT
            regs[Nbtp / 4] = 0x06000A03;
            regs[0x0C / 4] = 0x00000A33;         // DBTP
            regs[0x28 / 4] = 0xFFFF0000;         // TOCC
            regs[Xidam / 4] = 0x1FFFFFFF;
            Update();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return 0x32141218;        // CREL
            case 0x04: return 0x87654321;        // ENDN
            case 0x44: return 0x00000707;        // PSR: no error, no bus-off
            case RxF0S: return Status(0);
            case RxF1S: return Status(1);
            case TxFqs: return 3;                // all three buffers free: a frame leaves at once
            case TxBrp: return 0;
            default: return offset >= 0 && offset < Size ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            bool init = (regs[Cccr / 4] & 1) != 0, open = init && (regs[Cccr / 4] & 2) != 0;
            switch(offset)
            {
            case Cccr:
                if((value & 1) == 0 && init && !Clocked())
                {
                    this.Log(LogLevel.Warning, "the FDCAN's kernel clock (CCIPR.FDCANSEL) is off: it stays in initialisation");
                    value |= 1;
                }
                if((value & 1) == 0 || !init)
                {
                    value &= ~2u;                // CCE only while INIT is set
                }
                regs[Cccr / 4] = value & 0xF3FF;
                return;
            case Ir:
                regs[Ir / 4] &= ~value;
                Update();
                return;
            case Ie:
            case Ils:
            case Ile:
                regs[offset / 4] = value;
                Update();
                return;
            case RxF0A: Acknowledge(0, value & 7); return;
            case RxF1A: Acknowledge(1, value & 7); return;
            case TxBar:
                for(uint n = 0; n < 3; n++)
                {
                    if((value >> (int)n & 1) != 0 && !init) { Send(n); }
                }
                return;
            case TxBcr:
                regs[TxBcf / 4] |= value & 7;    // nothing waits: a cancelled buffer is empty already
                return;
            case 0x00: case 0x04: case 0x40: case 0x44: case RxF0S: case RxF1S: case TxFqs: case TxBrp: case TxBto: case TxBcf:
                return;                          // read only
            case Nbtp: case 0x0C: case 0x14: case 0x20: case 0x28: case 0x48: case RxGfc: case Xidam: case TxBc: case 0x100:
                if(open)
                {
                    regs[offset / 4] = value;
                }
                else
                {
                    this.Log(LogLevel.Warning, "write to 0x{0:X} without INIT and CCE: nothing happens", offset);
                }
                return;
            default:
                if(offset >= 0 && offset < Size) { regs[offset / 4] = value; }
                return;
            }
        }

        public void OnFrameReceived(CANMessageFrame f)
        {
            if((regs[Cccr / 4] & 1) != 0)
            {
                return;                          // in initialisation the controller is off the bus
            }
            var fifo = Filter(f, out var index);
            if(fifo < 0)
            {
                return;
            }
            if(level[fifo] == 3)
            {
                if((regs[RxGfc / 4] >> (9 - fifo) & 1) == 0)   // F0OM is bit 9, F1OM bit 8
                {
                    regs[Ir / 4] |= 4u << 3 * fifo;            // message lost
                    lost[fifo] = true;
                    Update();
                    return;
                }
                get[fifo] = (get[fifo] + 1) % 3;
                level[fifo]--;
            }
            ulong at = ram + (fifo == 0 ? 0xB0ul : 0x188ul) + 72ul * (uint)((get[fifo] + level[fifo]) % 3);
            var data = f.Data ?? new byte[0];
            int n = Math.Min(data.Length, 8);
            machine.SystemBus.WriteDoubleWord(at, (f.ExtendedFormat ? f.Id | 1u << 30 : f.Id << 18) | (f.RemoteFrame ? 1u << 29 : 0));
            machine.SystemBus.WriteDoubleWord(at + 4, (uint)n << 16 | (index < 0 ? 1u << 31 : (uint)index << 24));
            var bytes = new byte[8];
            Array.Copy(data, bytes, n);
            machine.SystemBus.WriteDoubleWord(at + 8, BitConverter.ToUInt32(bytes, 0));
            machine.SystemBus.WriteDoubleWord(at + 12, BitConverter.ToUInt32(bytes, 4));
            level[fifo]++;
            regs[Ir / 4] |= (level[fifo] == 3 ? 3u : 1u) << 3 * fifo;   // new message, full
            Update();
        }

        // FIFO 0 or 1, or -1 for a frame that is refused; index is the filter that took it, -1 for none
        private int Filter(CANMessageFrame f, out int index)
        {
            uint gfc = regs[RxGfc / 4], id = f.Id;
            index = -1;
            if(f.RemoteFrame && (gfc >> (f.ExtendedFormat ? 0 : 1) & 1) != 0)
            {
                return -1;                       // RRFE, RRFS
            }
            int count = Math.Min((int)(f.ExtendedFormat ? gfc >> 24 & 0xF : gfc >> 16 & 0x1F), f.ExtendedFormat ? 8 : 28);
            for(int k = 0; k < count; k++)
            {
                uint kind, target, one, two;
                if(f.ExtendedFormat)
                {
                    uint a = Ram(0x70 + 8 * k), b = Ram(0x74 + 8 * k);
                    kind = b >> 30; target = a >> 29; one = a & 0x1FFFFFFF; two = b & 0x1FFFFFFF;
                }
                else
                {
                    uint a = Ram(4 * k);
                    kind = a >> 30; target = a >> 27 & 7; one = a >> 16 & 0x7FF; two = a & 0x7FF;
                }
                if(target == 0 || (kind == 3 && !f.ExtendedFormat))
                {
                    continue;                    // the element is off
                }
                bool hit = kind == 1 ? id == one || id == two : kind == 2 ? (id & two) == (one & two) : id >= one && id <= two;
                if(hit)
                {
                    index = k;
                    return target == 1 || target == 5 ? 0 : target == 2 || target == 6 ? 1 : -1;
                }
            }
            uint rest = gfc >> (f.ExtendedFormat ? 2 : 4) & 3;
            return rest < 2 ? (int)rest : -1;
        }

        private void Send(uint n)
        {
            ulong at = 0x278 + 72 * n;
            uint t0 = Ram((long)at), t1 = Ram((long)at + 4);
            if((t1 & 3u << 20) != 0)
            {
                this.Log(LogLevel.Warning, "a CAN FD frame is asked for: not modelled, sent as a classic one");
            }
            var data = new byte[(t0 & 1u << 29) != 0 ? 0 : Math.Min((int)(t1 >> 16 & 0xF), 8)];
            for(int k = 0; k < data.Length; k++)
            {
                data[k] = (byte)(Ram((long)at + 8 + (k & 4)) >> 8 * (k & 3));
            }
            bool ext = (t0 & 1u << 30) != 0;
            FrameSent?.Invoke(new CANMessageFrame(ext ? t0 & 0x1FFFFFFF : t0 >> 18 & 0x7FF, data, ext, (t0 & 1u << 29) != 0));
            regs[TxBto / 4] |= 1u << (int)n;
            regs[TxBcf / 4] &= ~(1u << (int)n);
            regs[Ir / 4] |= 1u << 7 | 1u << 9;   // TC, TFE
            Update();
        }

        private void Acknowledge(int fifo, uint index)
        {
            while(level[fifo] > 0)               // everything up to this element is given back
            {
                var done = get[fifo] == index;
                get[fifo] = (get[fifo] + 1) % 3;
                level[fifo]--;
                lost[fifo] = false;
                if(done) { break; }
            }
        }

        private uint Status(int fifo) => (uint)level[fifo] | (uint)get[fifo] << 8 | (uint)((get[fifo] + level[fifo]) % 3) << 16
                                         | (level[fifo] == 3 ? 1u << 24 : 0) | (lost[fifo] ? 1u << 25 : 0);

        private uint Ram(long offset) => machine.SystemBus.ReadDoubleWord(ram + (ulong)offset);

        private bool Clocked()
        {
            uint cr = machine.SystemBus.ReadDoubleWord(rcc);
            switch(machine.SystemBus.ReadDoubleWord(rcc + 0x88) >> 24 & 3)
            {
            case 0: return (cr & 1u << 17) != 0;                                                                          // HSE
            case 1: return (cr & 1u << 25) != 0 && (machine.SystemBus.ReadDoubleWord(rcc + 0x0C) & 1u << 20) != 0;         // PLL "Q"
            case 2: return true;                                                                                          // PCLK1
            default: return false;
            }
        }

        private void Update()
        {
            uint active = regs[Ir / 4] & regs[Ie / 4], one = 0;
            uint[] groups = { 0x7, 0x38, 0x1C0, 0x1E00, 0x6000, 0x30000, 0xFC0000 };   // ILS: a group of flags a bit
            for(int k = 0; k < groups.Length; k++)
            {
                if((regs[Ils / 4] >> k & 1) != 0) { one |= groups[k]; }
            }
            IT0.Set((active & ~one) != 0 && (regs[Ile / 4] & 1) != 0);
            IT1.Set((active & one) != 0 && (regs[Ile / 4] & 2) != 0);
        }

        private readonly IMachine machine;
        private readonly ulong ram, rcc;
        private readonly uint[] regs = new uint[0x100];
        private readonly int[] level = new int[2], get = new int[2];
        private readonly bool[] lost = new bool[2];

        private const long Cccr = 0x18, Nbtp = 0x1C, Ir = 0x50, Ie = 0x54, Ils = 0x58, Ile = 0x5C, RxGfc = 0x80, Xidam = 0x84, RxF0S = 0x90, RxF0A = 0x94,
                           RxF1S = 0x98, RxF1A = 0x9C, TxBc = 0xC0, TxFqs = 0xC4, TxBrp = 0xC8, TxBar = 0xCC, TxBcr = 0xD0, TxBto = 0xD4, TxBcf = 0xD8;
    }
}
