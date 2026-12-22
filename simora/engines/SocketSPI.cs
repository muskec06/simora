// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora S1-03: an SPI peripheral for Renode that forwards the bytes of one SPI bus to the device models in
// another process over TCP, with the chip-select pins the firmware drives. Renode's STM32 SPI holds one
// peripheral per bus and has no chip select of its own (firmware drives CS as a GPIO), so this peripheral
// stands for every device on the bus and the model side picks the device by chip select.
// Loaded with `include @SocketSPI.cs`; created and wired in one platform description:
//   tzspi1: SPI.SimoraSocketSPI @ spi1
//       port: 5556
//       pins: "PA4 PB0"
//   gpioPortA:
//       4 -> tzspi1@0
//   gpioPortB:
//       0 -> tzspi1@1
// Protocol (simora/bridge.py, SpiBusServer): "C <pin> <level>" (no answer), "X <hex byte>" -> "<hex byte>",
// "RESET" -> "OK". Every line ends with " @<virtual ns>" so strict models can hold their datasheet timing.
using System;
using System.Globalization;
using System.IO;
using System.Net.Sockets;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Logging;

namespace Antmicro.Renode.Peripherals.SPI
{
    public class SimoraSocketSPI : ISPIPeripheral, IGPIOReceiver
    {
        public SimoraSocketSPI(int port, string pins)
        {
            this.pins = pins.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            this.port = port;
            Connect();
        }

        // Not part of a snapshot (S3-02 hibernation): after Load the bridge connects to the model again.
        private void Connect()
        {
            client = new TcpClient("127.0.0.1", port);
            client.NoDelay = true;
            var stream = client.GetStream();
            reader = new StreamReader(stream);
            writer = new StreamWriter(stream) { AutoFlush = true, NewLine = "\n" };
        }

        // Chip-select input i is the i-th name in pins. A GPIO connection reports every output write of the
        // pin; only changes go to the model.
        public void OnGPIO(int number, bool value)
        {
            if(number < 0 || number >= pins.Length)
            {
                return;
            }
            lock(client)
            {
                if(last[number] == (value ? 1 : 0))
                {
                    return;
                }
                last[number] = value ? 1 : 0;
                writer.WriteLine(Stamp("C " + pins[number] + " " + last[number]));
            }
        }

        public byte Transmit(byte data)
        {
            var answer = Ask("X " + data.ToString("X2"));
            try
            {
                return Convert.ToByte(answer.Trim(), 16);
            }
            catch(FormatException)
            {
                this.Log(LogLevel.Error, "model answered {0}", answer);
                return 0xFF;
            }
        }

        public void FinishTransmission()
        {
            // The chip-select lines end a cycle; Renode's STM32 SPI calls this only when SPE is cleared.
        }

        public void Reset()
        {
            Ask("RESET");
        }

        private string Ask(string line)
        {
            lock(this)
            {
                if(client == null)
                {
                    Connect();
                }
                writer.WriteLine(Stamp(line));
                var answer = reader.ReadLine();
                if(answer == null)
                {
                    this.Log(LogLevel.Error, "model closed the connection");
                    return "FF";
                }
                return ApplyLines(answer);
            }
        }

        // An answer may end in " L <port>:<pin> <level> ...": the model's output lines (an expander's INT) changed
        // during this transfer; the GPIO port takes the level now, on the same bus cycle. Returns the answer without it.
        private string ApplyLines(string answer)
        {
            var at = answer.IndexOf(" L ", StringComparison.Ordinal);
            if(at < 0 || machine == null)
            {
                return at < 0 ? answer : answer.Substring(0, at);
            }
            var t = answer.Substring(at + 3).Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            for(var i = 0; i + 1 < t.Length; i += 2)
            {
                var colon = t[i].LastIndexOf(':');
                IPeripheral per;
                if(colon > 0 && machine.TryGetByName("sysbus." + t[i].Substring(0, colon), out per) && per is IGPIOReceiver gpio)
                {
                    gpio.OnGPIO(int.Parse(t[i].Substring(colon + 1), CultureInfo.InvariantCulture), t[i + 1] != "0");
                }
            }
            return answer.Substring(0, at);
        }

        // Called with the client lock held.
        private string Stamp(string line)
        {
            if(machine == null)
            {
                EmulationManager.Instance.CurrentEmulation.TryGetMachineForPeripheral(this, out machine);
            }
            if(machine == null)
            {
                return line;
            }
            return line + " @" + ((long)machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds * 1000).ToString(CultureInfo.InvariantCulture);
        }

        [Transient]
        private IMachine machine;
        private readonly string[] pins;
        private readonly int port;
        private readonly int[] last = { -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1 };
        [Transient]
        private TcpClient client;
        [Transient]
        private StreamReader reader;
        [Transient]
        private StreamWriter writer;
    }
}
