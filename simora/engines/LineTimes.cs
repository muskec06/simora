// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: when each line of the console ended. Beside the UART's file backend, which has the bytes and no times: one line of text for each '\n',
// the virtual time in ns. renode.py loads this file and
//   lineTimes: Miscellaneous.SimoraLineTimes @ sysbus 0xDFF10000
//   sysbus.lineTimes Attach sysbus.usart2Pins "/path/lines.txt"        (again after Load: neither the listener nor the file is in a snapshot)
using System.IO;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.UART;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraLineTimes : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraLineTimes(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 4;

        public void Reset()
        {
        }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        public void Attach(IUART uart, string path)
        {
            writer = new StreamWriter(path, true) { AutoFlush = true };
            uart.CharReceived += Heard;
        }

        private void Heard(byte value)
        {
            if(value != '\n')
            {
                return;
            }
            if(machine.SystemBus.TryGetCurrentCPU(out var current) && current is TranslationCPU cpu)
            {
                cpu.SyncTime();   // else the start of the CPU's quantum
            }
            writer.WriteLine((long)(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds * 1000));
        }

        private readonly IMachine machine;
        [Transient]
        private StreamWriter writer;
    }
}
