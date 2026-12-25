// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: tells every sector erase of Renode's STM32F4 and STM32H7 flash controllers in the log, as Simora's own flash units do:
//   flash erase 0x<address> 0x<size>
// simora/flashwear.py counts them. renode.py loads this file and
//   flashTell: Miscellaneous.SimoraFlashTell @ sysbus 0xDFF50000 { h7: true }
// and calls `sysbus.flashTell Attach "flash_controller"` once the platform is complete. It watches writes to the control register:
// F4 (RM0383 chapter 3): CR 0x10, SER bit 1, SNB bits 3..7, STRT bit 16, LOCK bit 31; sectors 4 x 16 KB, 64 KB, then 128 KB, the second bank
// from SNB 16. H7 (RM0433 chapter 4): CR1 0x0C and CR2 0x10C, SER bit 2, START bit 7, SNB bits 8..10, LOCK bit 0, sectors of 128 KB.
// Not told: mass erase.
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraFlashTell : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraFlashTell(IMachine machine, bool h7 = false)
        {
            this.machine = machine;
            this.h7 = h7;
        }

        public long Size => 4;

        public void Reset()
        {
        }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        public void Attach(string controller)
        {
            if(!machine.TryGetByName("sysbus." + controller, out IBusPeripheral flash))
            {
                this.Log(LogLevel.Error, "no {0} in this platform", controller);
                return;
            }
            machine.SystemBus.SetHookBeforePeripheralWrite<uint>(flash, (v, off) =>
            {
                Written(off, v);
                return v;
            });
        }

        private void Written(long offset, uint value)
        {
            if(h7 && (offset == 0x0C || offset == 0x10C) && (value & 0x85) == 0x84)
            {
                Tell((offset == 0x0C ? 0x08000000u : 0x08100000u) + ((value >> 8) & 7) * 0x20000u, 0x20000);
            }
            else if(!h7 && offset == 0x10 && (value & 0x80010002) == 0x00010002)
            {
                uint snb = (value >> 3) & 0x1F, s = snb & 0xF;
                Tell((snb < 16 ? 0x08000000u : 0x08100000u) + (s < 4 ? s * 0x4000u : s == 4 ? 0x10000u : (s - 4) * 0x20000u),
                     s < 4 ? 0x4000u : s == 4 ? 0x10000u : 0x20000u);
            }
        }

        private void Tell(uint address, uint size)
        {
            this.Log(LogLevel.Info, "flash erase 0x{0:X8} 0x{1:X}", address, size);
            if(machine.TryGetByName("sysbus.flashKeep", out IDoubleWordPeripheral keep))   // a power cut is waiting for an erase (FlashKeep.cs)
            {
                keep.WriteDoubleWord(0, (uint)size);
                keep.WriteDoubleWord(4, (uint)address);
            }
        }

        private readonly IMachine machine;
        private readonly bool h7;
    }
}
