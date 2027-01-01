// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora S0-02: an I2C peripheral for Renode that forwards every transaction to a device model in
// another process over TCP (one line per request, one line per answer). Loaded with
//   include @SocketI2C.cs
// and attached with
//   bme: I2C.SimoraSocketI2C @ i2c1 0x76 { port: 5555; readAhead: 32 }
// Protocol: "W <hex bytes>" -> "OK", "R <count>" -> "<hex bytes>", "F" (stop) -> "OK",
// "RESET" -> "OK", "SET <input> <value>" -> "OK", "A" (a read is addressed) -> "OK" | "NACK",
// "S" (a write is addressed) -> "OK" | "NACK" | "OK N FE5400": the last byte of this write will not be acknowledged.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net.Sockets;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.I2C
{
    public class SimoraSocketI2C : II2CPeripheral
    {
        // readAhead: Renode 1.15.3's STM32F4_I2C calls Read(1) once per transfer and serves the
        // rest of a multi-byte read from what that call returned (an empty FIFO gives zeros or a
        // timeout). With readAhead > 1 the bridge answers each Read with at least that many bytes.
        // Right for register devices (each transfer starts by writing the register address); wrong
        // for devices whose reads consume data (FIFOs): those keep readAhead = 1.
        public SimoraSocketI2C(int port, int readAhead = 1)
        {
            this.readAhead = Math.Max(1, readAhead);
            this.port = port;
            Connect();
        }

        // The connection is not part of a snapshot (Save/Load, S3-02 hibernation): after Load the bridge
        // connects again to the same port, where the model's server still listens.
        private void Connect()
        {
            client = new TcpClient("127.0.0.1", port);
            client.NoDelay = true;
            var stream = client.GetStream();
            reader = new StreamReader(stream);
            writer = new StreamWriter(stream) { AutoFlush = true, NewLine = "\n" };
        }

        // From the monitor: what the chip needs for this bus (ChipSetup.cs has the format).
        public void Needs(string busName, string text)
        {
            bus = busName;
            needs = text;
        }

        public void Write(byte[] data)
        {
            if(Missing() != "")
            {
                return;
            }
            Ask("W " + string.Join(" ", data.Select(b => b.ToString("X2"))));
        }

        public byte[] Read(int count = 1)
        {
            if(Missing() != "")
            {
                return Enumerable.Repeat((byte)0xFF, count).ToArray();
            }
            var answer = Ask("R " + Math.Max(count, readAhead).ToString(CultureInfo.InvariantCulture));
            return answer.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries)
                         .Select(h => Convert.ToByte(h, 16)).ToArray();
        }

        // From the monitor: how the unit's registers give the clock rate of a transfer, which goes with its address ("S <Hz>").
        // v1: PCLK in MHz from CR2 (at) and the divider in CCR (at + 0x18). v2: TIMINGR (at) with the unit's clock hz / the APB prescaler
        // (3 bits at preShift of the RCC register preAt; 0: hz as it is), and 4 clocks + 100 ns to see the edges. nrf52: FREQUENCY (at). unit: BusHz() of the unit's model.
        public void Rate(string kind, ulong hz, ulong at, ulong preAt, int preShift)
        {
            rate = kind;
            coreHz = hz;
            rateAt = at;
            this.preAt = preAt;
            this.preShift = preShift;
        }

        private string Hz()
        {
            if(string.IsNullOrEmpty(rate))
            {
                return "";
            }
            if(machine == null)
            {
                EmulationManager.Instance.CurrentEmulation.TryGetMachineForPeripheral(this, out machine);
            }
            if(rate == "unit")       // the unit's own model says it (Numicro.cs)
            {
                machine.TryGetByName("sysbus." + bus, out IPeripheral unit);
                return " " + ((ulong)unit.GetType().GetMethod("BusHz").Invoke(unit, null)).ToString(CultureInfo.InvariantCulture);
            }
            ulong value = machine.SystemBus.ReadDoubleWord(rateAt), result;
            if(rate == "nrf52")
            {
                result = value * 16000000 >> 32;
            }
            else if(rate == "v1")
            {
                ulong ccr = machine.SystemBus.ReadDoubleWord(rateAt + 0x18), n = Math.Max(1, ccr & 0xFFF);
                result = (value & 0x3F) * 1000000 / (n * ((ccr >> 15 & 1) == 0 ? 2u : (ccr >> 14 & 1) == 0 ? 3u : 25u));
            }
            else
            {
                var apb = preAt == 0 ? 0 : (int)(machine.SystemBus.ReadDoubleWord(preAt) >> preShift & 7);
                double clock = coreHz == 0 ? TreeClock(preShift) : coreHz >> (apb >= 4 ? apb - 3 : 0);
                double ticks = ((value >> 28) + 1) * ((value & 0xFF) + (value >> 8 & 0xFF) + 2) + 4;
                result = (ulong)(1 / (ticks / clock + 100e-9));
            }
            return " " + result.ToString(CultureInfo.InvariantCulture);
        }

        // Rate with hz 0: the clock of I2C unit n as the firmware set it (ClockTree.cs, by reflection).
        private ulong TreeClock(int n)
        {
            machine.TryGetByName("sysbus.clockTree", out IPeripheral tree);
            return (ulong)tree.GetType().GetMethod("I2c").Invoke(tree, new object[] { n });
        }

        // Called by Simora's STM32 I2C controller (Stm32I2c.cs, through reflection: each included .cs is its own
        // assembly) at the address phase of a read: a model that is still measuring refuses it (SHT4x).
        public bool AcceptsRead()
        {
            return Missing() == "" && Ask("A" + Hz()) != "NACK";
        }

        // The same at the address phase of a write: a part behind a closed TCA9548A channel refuses it.
        public bool AcceptsWrite()
        {
            refused = "";
            if(Missing() != "")
            {
                return false;
            }
            var answer = Ask("S" + Hz());
            if(answer.StartsWith("OK N ", StringComparison.Ordinal))
            {
                refused = answer.Substring(5);
            }
            return answer != "NACK";
        }

        // Does the part refuse the last of these bytes, all that were written since its address?
        public bool Refuses(List<byte> written)
        {
            return refused != "" && refused.Length == 2 * written.Count && refused == string.Concat(written.Select(b => b.ToString("X2")));
        }

        // The clock of the bus as the firmware set it (0: not known), for the time of a transfer
        public ulong BusHz()
        {
            var hz = Hz();
            return hz == "" ? 0 : ulong.Parse(hz, CultureInfo.InvariantCulture);
        }

        public void FinishTransmission()
        {
            Ask("F");
        }

        public void Reset()
        {
            Ask("RESET");
        }

        // From the monitor: sysbus.i2c1.tzp_bme SetInput "temperature_c" 31.5
        public void SetInput(string name, double value)
        {
            Ask("SET " + name + " " + value.ToString(CultureInfo.InvariantCulture));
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
                    var number = int.Parse(t[i].Substring(colon + 1), CultureInfo.InvariantCulture);
                    var later = t[i + 1].IndexOf('+');   // "<level>+<ns>": then; a change without a time takes the place of one that waits
                    LimitTimer timer;
                    if(timers.TryGetValue(t[i], out timer))
                    {
                        timer.Enabled = false;
                    }
                    if(later < 0)
                    {
                        gpio.OnGPIO(number, t[i + 1] != "0");
                        continue;
                    }
                    if(timer == null)
                    {
                        timers[t[i]] = timer = new LimitTimer(machine.ClockSource, 16000000, this, "simora-line-" + t[i], 1, Direction.Descending,
                                                              false, WorkMode.OneShot, true, false, 1);
                        var pin = t[i];
                        timer.LimitReached += () => gpio.OnGPIO(number, levels[pin]);
                    }
                    levels[t[i]] = t[i + 1][0] != '0';
                    timer.Limit = Math.Max(1, ulong.Parse(t[i + 1].Substring(later + 1), CultureInfo.InvariantCulture) * 2 / 125);   // 62.5 ns a tick
                    timer.ResetValue();
                    timer.Enabled = true;
                }
            }
            return answer.Substring(0, at);
        }

        // ChipSetup.cs, another assembly: what the chip lacks for this bus ("" when it is ready or nothing was asked).
        private string Missing()
        {
            if(string.IsNullOrEmpty(needs))
            {
                return "";
            }
            if(machine == null)
            {
                EmulationManager.Instance.CurrentEmulation.TryGetMachineForPeripheral(this, out machine);
            }
            if(setup == null)
            {
                machine.TryGetByName("sysbus.chipSetup", out setup);
                missing = setup.GetType().GetMethod("Missing");
            }
            var lacks = (string)missing.Invoke(setup, new object[] { needs });
            if(lacks != said)
            {
                said = lacks;
                if(lacks != "")
                {
                    this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", bus, lacks);
                }
            }
            return lacks;
        }

        // Each line ends with " @<virtual ns>" so models can hold their datasheet timing (strict models).
        private string Ask(string line)
        {
            lock(this)
            {
                if(client == null)
                {
                    Connect();
                }
                if(machine == null)
                {
                    EmulationManager.Instance.CurrentEmulation.TryGetMachineForPeripheral(this, out machine);
                }
                if(machine != null)
                {
                    line += " @" + ((long)machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds * 1000).ToString(CultureInfo.InvariantCulture);
                }
                writer.WriteLine(line);
                var answer = reader.ReadLine();
                if(answer == null)
                {
                    this.Log(LogLevel.Error, "model closed the connection");
                    return "";
                }
                return ApplyLines(answer);
            }
        }

        private string refused = "";
        private readonly Dictionary<string, LimitTimer> timers = new Dictionary<string, LimitTimer>();   // lines that change later
        private readonly Dictionary<string, bool> levels = new Dictionary<string, bool>();
        private string needs = "", bus = "", said = "";
        [Transient]
        private IPeripheral setup;
        [Transient]
        private System.Reflection.MethodInfo missing;
        [Transient]
        private IMachine machine;
        private string rate;
        private ulong coreHz, rateAt, preAt;
        private int preShift;
        private readonly int readAhead;
        private readonly int port;
        [Transient]
        private TcpClient client;
        [Transient]
        private StreamReader reader;
        [Transient]
        private StreamWriter writer;
    }
}
