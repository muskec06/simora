// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT FlexCAN controller (classic CAN, message buffers at 0x80 in the 16-byte layout) for Renode, which
// has no FlexCAN model. It implements ICAN, so CanBridge.cs can attach it to the runner's CAN service (renode.py loads
// this file with `include @ImxrtFlexCan.cs` and adds `can1: CAN.SimoraImxrtFlexCan @ sysbus 0x401D0000` with
// `IRQ -> nvic@36`, CAN2 at 0x401D4000 IRQ 37).
// Register layout and the message-buffer codes follow NXP's MIMXRT1064.h and the SDK's fsl_flexcan.h.
// Modelled: MCR (MDIS/HALT/FRZ/SOFTRST with LPMACK, FRZACK and NOTRDY derived), CTRL1 and the other registers as
// storage, RXMGMASK (0x10, global mask; with MCR.IRMQ the buffer's own, RXIMR at 0x880) and IMASK1, 2 (0x28, 0x24) / IFLAG1, 2 (0x30, 0x2C) with the interrupt line. A transmit buffer written with code 0xC
// sends its frame at once (every frame is acknowledged), the buffer goes back to code 0x8 and its IFLAG1 bit is set.
// A received frame goes to the first receive buffer (code 0x4 EMPTY, or FULL/OVERRUN when not yet read) whose ID
// matches under RXMGMASK and whose IDE equals the frame's; it becomes FULL (0x2) and sets its IFLAG1 bit; a FULL buffer
// that is hit again becomes OVERRUN (0x6) and takes the new frame.
// Not modelled: bit timing and bus errors, the Rx FIFO, remote-frame answers, time stamps,
// CAN FD, the lock rules for reading a buffer.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.CAN;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.CAN
{
    public class SimoraImxrtFlexCan : IDoubleWordPeripheral, IKnownSize, ICAN, IGPIOReceiver
    {
        public SimoraImxrtFlexCan(IMachine machine)
        {
            this.machine = machine;
            IRQ = new GPIO();
            Reset();
        }

        public GPIO IRQ { get; }
        public long Size => 0x4000;
        public event Action<CANMessageFrame> FrameSent;

        public void OnGPIO(int number, bool value) { }

        public void Reset()
        {
            Array.Clear(regs, 0, regs.Length);
            mcr = 0xD890000F;
            iflag = 0;
            imask = 0;
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x0: return mcr;
            case 0x8: return 0;            // TIMER
            case 0x10: return rxmgmask;
            case 0x24: return (uint)(imask >> 32);
            case 0x28: return (uint)imask;
            case 0x2C: return (uint)(iflag >> 32);
            case 0x30: return (uint)iflag;
            default: return Reg(offset);
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x0: WriteMcr(value); return;
            case 0x8: return;
            case 0x10: rxmgmask = value; return;
            case 0x24: imask = (imask & 0xFFFFFFFF) | (ulong)value << 32; Update(); return;
            case 0x28: imask = (imask & ~0xFFFFFFFFUL) | value; Update(); return;
            case 0x2C: iflag &= ~((ulong)value << 32); Update(); return;
            case 0x30: iflag &= ~(ulong)value; Update(); return;   // write 1 to clear
            }
            SetReg(offset, value);
            if(offset >= 0x80 && offset < 0x80 + 16 * Buffers && offset % 16 == 0 && (mcr & 0x80000000) == 0)
            {
                TryTransmit((int)(offset - 0x80) / 16);
            }
        }

        public void OnFrameReceived(CANMessageFrame f)
        {
            if((mcr & 0x80000000) != 0 || (mcr & 0x10000000) != 0)
            {
                return;   // disabled or halted
            }
            var mbCount = (int)(mcr & 0x7F) + 1;
            for(var i = 0; i < Math.Min(mbCount, Buffers); i++)
            {
                var cs = Reg(0x80 + 16 * i);
                var code = (cs >> 24) & 0xF;
                if(code != 4 && code != 2 && code != 6)
                {
                    continue;
                }
                var ide = ((cs >> 21) & 1) != 0;
                if(ide != f.ExtendedFormat)
                {
                    continue;
                }
                var id = Reg(0x84 + 16 * i);
                var mine = ide ? id & 0x1FFFFFFF : (id >> 18) & 0x7FF;
                var all = (mcr & 0x10000) != 0 ? Reg(0x880 + 4 * i) : rxmgmask;      // IRMQ
                var mask = ide ? all & 0x1FFFFFFF : (all >> 18) & 0x7FF;
                if((mine & mask) != (f.Id & mask))
                {
                    continue;
                }
                var data = f.Data ?? new byte[0];
                var dlc = (uint)Math.Min(data.Length, 8);
                var w0 = 0u;
                var w1 = 0u;
                for(var k = 0; k < 8; k++)
                {
                    var b = k < data.Length ? data[k] : (byte)0;
                    if(k < 4) w0 |= (uint)b << (24 - 8 * k); else w1 |= (uint)b << (24 - 8 * (k - 4));
                }
                SetReg(0x88 + 16 * i, w0);
                SetReg(0x8C + 16 * i, w1);
                SetReg(0x84 + 16 * i, ide ? f.Id & 0x1FFFFFFF : (f.Id & 0x7FF) << 18);
                var newCode = code == 4 ? 2u : 6u;
                SetReg(0x80 + 16 * i, (newCode << 24) | (ide ? 1u << 21 : 0) | (f.RemoteFrame ? 1u << 20 : 0) | (dlc << 16));
                iflag |= 1UL << i;
                Update();
                return;
            }
        }

        private void WriteMcr(uint value)
        {
            var soft = (value & 0x02000000) != 0;
            mcr = value & ~0x02000000u;
            if(soft)
            {
                Array.Clear(regs, 0, regs.Length);   // buffers and the other registers; MCR keeps its bits
                iflag = 0;
                imask = 0;
                rxmgmask = 0;
            }
            // derived status bits: LPMACK 20 (MDIS), FRZACK 24 (HALT and FRZ or MDIS), NOTRDY 27 (HALT or MDIS)
            mcr &= ~((1u << 20) | (1u << 24) | (1u << 27));
            var mdis = (mcr & 0x80000000) != 0;
            var halt = (mcr & 0x10000000) != 0;
            var frz = (mcr & 0x40000000) != 0;
            if(mdis) mcr |= 1u << 20;
            if((halt && frz) || mdis) mcr |= 1u << 24;
            if(halt || mdis) mcr |= 1u << 27;
            Update();
        }

        private void TryTransmit(int n)
        {
            var at = 0x80 + 16 * n;
            if(n > (int)(mcr & 0x7F))
            {
                return;   // above MAXMB
            }
            var cs = Reg(at);
            var code = (cs >> 24) & 0xF;
            if(code != 0xC || (mcr & 0x10000000) != 0)
            {
                return;
            }
            var ide = ((cs >> 21) & 1) != 0;
            var rtr = ((cs >> 20) & 1) != 0;
            var dlc = Math.Min((int)((cs >> 16) & 0xF), 8);
            var idReg = Reg(at + 4);
            var id = ide ? idReg & 0x1FFFFFFF : (idReg >> 18) & 0x7FF;
            var data = new byte[dlc];
            for(var k = 0; k < dlc; k++)
            {
                var w = Reg(at + (k < 4 ? 8 : 12));
                data[k] = (byte)(w >> (24 - 8 * (k % 4)));
            }
            SetReg(at, (cs & ~(0xFu << 24)) | (0x8u << 24));
            iflag |= 1UL << n;
            Update();
            FrameSent?.Invoke(new CANMessageFrame(id, data, ide, rtr));
        }

        private uint Reg(long offset)
        {
            var i = (int)(offset >> 2);
            return i >= 0 && i < regs.Length ? regs[i] : 0;
        }

        private void SetReg(long offset, uint value)
        {
            var i = (int)(offset >> 2);
            if(i >= 0 && i < regs.Length)
            {
                regs[i] = value;
            }
        }

        private void Update()
        {
            IRQ.Set((iflag & imask) != 0);
        }

        private readonly IMachine machine;
        private readonly uint[] regs = new uint[0x1000];
        private const int Buffers = 64;
        private uint mcr, rxmgmask;
        private ulong iflag, imask;
    }
}
