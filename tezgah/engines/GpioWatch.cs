// Tezgah: records GPIO output changes with virtual time, for scenario expectations on pins.
// Loaded with `include @GpioWatch.cs`; created and wired in one platform description (a peripheral at
// `@ none` cannot be named from the monitor or from a later description):
//   tzgpio: Miscellaneous.TezgahGpioWatch @ none
//       path: "/tmp/run/gpio.log"
//   gpioPortC:
//       13 -> tzgpio@0
// Each change is appended to the file as "<input> <level> <seconds>" (input = the index the runner gave
// the pin); the runner reads the file after each time slice, as it does the UART log.
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class TezgahGpioWatch : IGPIOReceiver
    {
        public TezgahGpioWatch(IMachine machine, string path)
        {
            this.machine = machine;
            writer = new StreamWriter(path, false) { AutoFlush = true };
        }

        public void OnGPIO(int number, bool value)
        {
            var t = machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds;
            lock(writer)
            {
                writer.WriteLine(string.Format(CultureInfo.InvariantCulture, "{0} {1} {2:F6}", number, value ? 1 : 0, t));
            }
        }

        public void Reset()
        {
        }

        private readonly IMachine machine;
        private readonly StreamWriter writer;
    }
}
