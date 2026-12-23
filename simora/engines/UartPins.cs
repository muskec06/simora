// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a UART's TX and RX pins. Sits between a Renode UART and what is connected to it (console file, service terminals) and passes a
// byte only when the firmware has put the signal on a pin; otherwise the byte is lost, as on the chip. Renode's UARTs
// send whatever the pins say. renode.py connects to this instead of the UART on strict boards:
//   usart2Pins: UART.SimoraUartPins @ sysbus 0xDFFA0000 { uart: usart2; name: "usart2" }
//   sysbus.usart2Pins Needs "TX:..." "RX:..."        (the format of ChipSetup.cs, which must be loaded)
using System;
using Antmicro.Migrant;
using Antmicro.Migrant.Hooks;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.UART
{
    public class SimoraUartPins : IUART, IDoubleWordPeripheral, IKnownSize
    {
        public SimoraUartPins(IMachine machine, IUART uart, string name)
        {
            this.machine = machine;
            this.uart = uart;
            this.name = name;
            Listen();
        }

        [PostDeserialization]                            // Renode's UARTs leave their listeners out of a snapshot
        private void Listen()
        {
            uart.CharReceived -= Sent;
            uart.CharReceived += Sent;
        }

        [field: Transient]
        public event Action<byte> CharReceived;

        public uint BaudRate => uart.BaudRate;
        public Bits StopBits => uart.StopBits;
        public Parity ParityBit => uart.ParityBit;
        public long Size => 4;

        public void Needs(string tx, string rx)
        {
            txNeeds = tx;
            rxNeeds = rx;
        }

        public void WriteChar(byte value)
        {
            if(Ready(rxNeeds))
            {
                uart.WriteChar(value);
            }
        }

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        public void Reset()
        {
            said = "";
        }

        private void Sent(byte value)
        {
            if(Ready(txNeeds))
            {
                CharReceived?.Invoke(value);
            }
        }

        private bool Ready(string needs)
        {
            if(string.IsNullOrEmpty(needs))
            {
                return true;
            }
            if(setup == null)
            {
                machine.TryGetByName("sysbus.chipSetup", out setup);
                missing = setup.GetType().GetMethod("Missing");
            }
            var lacks = (string)missing.Invoke(setup, new object[] { needs });
            if(lacks != "" && lacks != said)
            {
                this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", name, lacks);
            }
            said = lacks;
            return lacks == "";
        }

        private readonly IMachine machine;
        private readonly IUART uart;
        private readonly string name;
        private string txNeeds = "", rxNeeds = "", said = "";
        [Transient]
        private IPeripheral setup;
        [Transient]
        private System.Reflection.MethodInfo missing;
    }
}
