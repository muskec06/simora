// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: an RS-485 transceiver between a UART of Simora and the service on the line (services.modbus.de), its DE and /RE on one pin of the chip.
// renode.py adds this text to Stm32Uart.cs and NrfUart.cs (no `using` here). A byte that goes out while the pin is low is lost; one that the pin cuts off arrives with
// ones from there on, as the line floats high; a byte from the line while the pin is high is lost. The other side waits 3.5 characters before it answers.
namespace Antmicro.Renode.Peripherals.UART
{
    internal class SimoraTransceiver
    {
        public SimoraTransceiver(Antmicro.Renode.Core.IMachine machine, Antmicro.Renode.Peripherals.IPeripheral uart, string port, int pin)
        {
            this.machine = machine;
            this.uart = uart;
            Antmicro.Renode.Peripherals.IPeripheral gpio;
            if(!machine.TryGetByName("sysbus." + port, out gpio)) { throw new Antmicro.Renode.Exceptions.RecoverableException("no " + port); }
            line = (Antmicro.Renode.Core.GPIO)((Antmicro.Renode.Core.INumberedGPIOOutput)gpio).Connections[pin];
            line.AddStateChangedHook(Changed);
        }

        // The first bit of a byte; byUnit: the UART works the pin itself (driver enable of the chip)
        public void Begin(bool byUnit, double rate)
        {
            bitRate = rate;
            held = byUnit;
            silent = !byUnit && !line.IsSet;
            cut = -1;
            sending = true;
            begun = Now();
        }

        // The end of its last stop bit: does it reach the other side, and as what?
        public bool End(ref uint value, int dataBits, double bits)
        {
            sending = false;
            answerFrom = Now() + 3.5 * bits / bitRate;
            if(silent) { Lacks("a transceiver that drives"); return false; }
            if(cut >= 0 && cut < dataBits + 0.5)
            {
                Lacks("a transceiver that drives to the end");
                if(cut < 0.5) { return false; }
                value |= ~0u << (int)System.Math.Max(0, System.Math.Ceiling(cut - 1.5));
                value &= (1u << dataBits) - 1;
            }
            return true;
        }

        public double Wait { get { return System.Math.Max(0, answerFrom - Now()); } }

        // A byte comes from the line: is the receiver of the transceiver on?
        public bool Hears(bool byUnit)
        {
            if(!byUnit && !line.IsSet) { return true; }
            Lacks("a transceiver that listens");
            return false;
        }

        private void Changed(bool high)
        {
            if(!high && sending && !held && !silent && cut < 0) { cut = (Now() - begun) * bitRate; }
        }

        private double Now()
        {
            Antmicro.Renode.Peripherals.CPU.ICPU current;
            if(machine.SystemBus.TryGetCurrentCPU(out current) && current is Antmicro.Renode.Peripherals.CPU.TranslationCPU cpu) { cpu.SyncTime(); }
            return machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds;
        }

        private void Lacks(string what)
        {
            Antmicro.Renode.Logging.Logger.LogAs(uart, Antmicro.Renode.Logging.LogLevel.Warning, "chip setup: {0} lacks {1}", machine.GetLocalName(uart), what);
        }

        private readonly Antmicro.Renode.Core.IMachine machine;
        private readonly Antmicro.Renode.Peripherals.IPeripheral uart;
        private readonly Antmicro.Renode.Core.GPIO line;
        private bool sending, silent, held;
        private double begun, cut, bitRate, answerFrom;
    }
}
