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
// "M <0..3> [<Hz>]" the clock mode and rate from here on (no answer), "RESET" -> "OK". Every line ends with " @<virtual ns>" so strict models can hold their datasheet timing.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net.Sockets;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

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
            mode = -1;
        }

        // Chip-select input i is the i-th name in pins. A GPIO connection reports every output write of the
        // pin; only changes go to the model.
        public void OnGPIO(int number, bool value)
        {
            if(number < 0 || number >= pins.Length)
            {
                return;
            }
            lock(this)
            {
                if(client == null)   // after a snapshot was loaded, before the first byte
                {
                    Connect();
                }
                if(last[number] == (value ? 1 : 0))
                {
                    return;
                }
                last[number] = value ? 1 : 0;
                high[number] |= value;
                ask = true;
                writer.WriteLine(Stamp("C " + pins[number] + " " + last[number]));
            }
        }

        // From the monitor: what the chip needs for this bus (ChipSetup.cs has the format).
        public void Needs(string busName, string text)
        {
            bus = busName;
            needs = text;
        }

        // From the monitor: the first `count` pins are chip selects (the rest D/C lines); bytes with none of them low go to SpiNobody.cs too.
        public void Selects(string busName, int count)
        {
            bus = busName;
            selects = count;
        }

        // From the monitor: the register of the unit with the clock polarity and phase bits (masks). The model side
        // hears the mode of a chip-select cycle when it changes ("M <0..3> <Hz>").
        public void Mode(ulong address, ulong polarity, ulong phase)
        {
            modeAt = address;
            cpol = polarity;
            cpha = phase;
        }

        // The same for a unit whose model gives the register back without these bits (Renode's LPSPI, TCR): what was written counts.
        public void ModeWritten(ulong address, ulong polarity, ulong phase)
        {
            Mode(address, polarity, phase);
            if(machine == null)
            {
                EmulationManager.Instance.CurrentEmulation.TryGetMachineForPeripheral(this, out machine);
            }
            machine.SystemBus.AddWatchpointHook(address, SysbusAccessWidth.DoubleWord, Access.Write, (cpu, addr, width, value) => { written = value; });
            sniff = true;
        }

        // From the monitor: how the unit's registers give its clock rate (0: not known). `hz` is the core clock that the scenario says.
        // stm32: hz / APB prescaler (3 bits at preShift of the RCC register preAt) / 2 << BR (3 bits at shift of the register at).
        // stm32h7: PLL1 Q = hz x P / Q (RCC_PLL1DIVR at preAt) / 2 << MBR. nrf52: FREQUENCY x 16 MHz / 2^32, two codes of SPIM3 aside.
        public void Rate(string kind, ulong hz, ulong at, int shift, ulong preAt, int preShift)
        {
            rate = kind;
            coreHz = hz;
            rateAt = at;
            rateShift = shift;
            this.preAt = preAt;
            this.preShift = preShift;
        }

        private ulong Hz()
        {
            if(string.IsNullOrEmpty(rate))
            {
                return 0;
            }
            var value = (ulong)machine.SystemBus.ReadDoubleWord(rateAt);
            if(rate == "nrf52")
            {
                return value == 0x0A000000 ? 16000000 : value == 0x14000000 ? 32000000 : value * 16000000 >> 32;
            }
            var pre = (ulong)machine.SystemBus.ReadDoubleWord(preAt);
            var coreHz = this.coreHz;
            if(coreHz == 0)                              // the clock the firmware set (ClockTree.cs, by reflection)
            {
                machine.TryGetByName("sysbus.clockTree", out IPeripheral tree);
                coreHz = (ulong)tree.GetType().GetProperty(rate == "stm32h7" ? "Sysclk" : "Hclk").GetValue(tree);
            }
            var divide = (int)((value >> rateShift) & 7) + 1;
            if(rate == "stm32h7")
            {
                return coreHz * (((pre >> 9) & 0x7F) + 1) / (((pre >> 16) & 0x7F) + 1) >> divide;
            }
            var apb = (int)((pre >> preShift) & 7);
            return coreHz >> (apb >= 4 ? apb - 3 : 0) >> divide;
        }

        public byte Transmit(byte data)
        {
            if(ask)                                      // once per chip-select cycle, not per byte
            {
                ask = false;
                lacks = Missing();
                TellMode();
            }
            if(lacks != "")
            {
                if(lacks.Contains("SCK") || lacks.Contains("clock"))
                {
                    return 0xFF;                         // no clock edge reaches the device
                }
                if(lacks.Contains("MOSI"))
                {
                    data = 0xFF;                         // the line floats
                }
            }
            var answer = Ask("X " + data.ToString("X2"));
            if(selects > 0 && !Enumerable.Range(0, Math.Min(selects, last.Length)).Any(i => last[i] == 0 && high[i]))
            {
                TellNobody();
            }
            try
            {
                return lacks.Contains("MISO") ? (byte)0xFF : Convert.ToByte(answer.Trim(), 16);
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

        private void TellMode()
        {
            if(modeAt == 0 && rate != "unit")
            {
                return;
            }
            if(machine == null)
            {
                EmulationManager.Instance.CurrentEmulation.TryGetMachineForPeripheral(this, out machine);
            }
            int now;
            ulong hz;
            if(rate == "unit")                           // the unit's own model says both (Numicro.cs)
            {
                machine.TryGetByName("sysbus." + bus, out IPeripheral unit);
                now = (int)unit.GetType().GetMethod("SpiMode").Invoke(unit, null);
                hz = (ulong)unit.GetType().GetMethod("BusHz").Invoke(unit, null);
            }
            else
            {
                var value = sniff ? written : (ulong)machine.SystemBus.ReadDoubleWord(modeAt);
                now = ((value & cpol) != 0 ? 2 : 0) | ((value & cpha) != 0 ? 1 : 0);
                hz = Hz();
            }
            if(now != mode || hz != toldHz)
            {
                mode = now;
                toldHz = hz;
                writer.WriteLine(Stamp("M " + now + " " + hz));
            }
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
            var lack = (string)missing.Invoke(setup, new object[] { needs });
            if(lack != said)
            {
                said = lack;
                if(lack != "")
                {
                    this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", bus, lack);
                }
            }
            return lack;
        }

        private void TellNobody()
        {
            if(nobody == null && machine != null && machine.TryGetByName("sysbus.spiNobody", out IPeripheral all))
            {
                nobody = (Action<string>)Delegate.CreateDelegate(typeof(Action<string>), all, "Byte");
            }
            nobody?.Invoke(bus);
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
        // during this transfer; the GPIO port takes the level now, on the same bus cycle, or after the ns behind "+". Returns the answer without it.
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

        private readonly Dictionary<string, LimitTimer> timers = new Dictionary<string, LimitTimer>();   // lines that change later
        private readonly Dictionary<string, bool> levels = new Dictionary<string, bool>();
        private string needs = "", bus = "", said = "", lacks = "";
        private ulong modeAt, cpol, cpha, written;
        private string rate;
        private ulong coreHz, rateAt, preAt, toldHz;
        private int rateShift, preShift, selects;
        private bool sniff;
        private int mode;
        private bool ask = true;
        [Transient]
        private IPeripheral setup;
        private readonly bool[] high = new bool[16];   // a select that never was high is a pin nobody drives (simora/bridge.py)
        [Transient]
        private Action<string> nobody;
        [Transient]
        private System.Reflection.MethodInfo missing;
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
