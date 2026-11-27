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
// "RESET" -> "OK".
using System;
using System.IO;
using System.Net.Sockets;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;

namespace Antmicro.Renode.Peripherals.SPI
{
    public class SimoraSocketSPI : ISPIPeripheral, IGPIOReceiver
    {
        public SimoraSocketSPI(int port, string pins)
        {
            this.pins = pins.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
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
                writer.WriteLine("C " + pins[number] + " " + last[number]);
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
            lock(client)
            {
                writer.WriteLine(line);
                var answer = reader.ReadLine();
                if(answer == null)
                {
                    this.Log(LogLevel.Error, "model closed the connection");
                    return "FF";
                }
                return answer;
            }
        }

        private readonly string[] pins;
        private readonly int[] last = { -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1 };
        private readonly TcpClient client;
        private readonly StreamReader reader;
        private readonly StreamWriter writer;
    }
}
