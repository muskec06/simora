// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: how long the chip idled and slept, for the battery estimate (simora/powertime.py). renode.py loads this file and
//   powerTime: Miscellaneous.SimoraPowerTime @ sysbus 0xDFF40000
// calls `sysbus.powerTime Attach <is it an nRF52>` once the platform is complete, and asks `sysbus.powerTime Read` for what there was so far:
//   the microseconds of executed instructions, and those of light sleep (WFI or WFE with SCB SCR.SLEEPDEEP: STOP on an STM32; on an nRF52 with the
//   crystal off) and of deep sleep (STANDBY, System OFF).
// `sysbus.powerTime Follow <DMIPS of the core for each MHz> <most MIPS>`: the clock models (ClockTree.cs, Numicro.cs) then tell every new core
// clock to Clock(), and the CPU executes that many instructions per second from the end of the time slice on. What is left was waiting. Not from the WFI hooks: Renode's clock moves in steps there, and a CPU that
// SysTick wakes each millisecond for 20 instructions seemed to run 4 to 6 % of the time (measured, STM32F411). The units that switch the core off (Stm32F4Pwr.cs, Stm32LpPwr.cs, Stm32H7Pwr.cs, NrfPower.cs) say so on input 0;
// the reset that ends such a sleep reaches Reset(). The sums live through resets, as the board's time does.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraPowerTime : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        public SimoraPowerTime(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 4;

        public void Reset() => Change(Awake);

        public uint ReadDoubleWord(long offset) => 0;

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        public void OnGPIO(int number, bool value) => Change(value ? Deep : Awake);

        // nrf: the sleep of an nRF52 is WFI with the crystal oscillator off (CLOCK HFCLKSTAT, SRC), SLEEPDEEP means nothing there
        // tells: a register whose bit 0 says that the chip sleeps (the M031: SLEEPDEEP is only half of it, Numicro.cs)
        public void Attach(bool nrf = false, ulong tells = 0)
        {
            this.tells = tells;
            this.nrf = nrf;
            foreach(var c in machine.SystemBus.GetCPUs())
            {
                if(c is TranslationCPU tc)
                {
                    cpu = tc;
                    tc.AddHookAtWfiStateChange(OnWfi);
                    return;
                }
            }
            this.Log(LogLevel.Error, "no CPU to watch");
        }

        public void Follow(double perMhz, uint most)
        {
            this.perMhz = perMhz;
            this.most = most;
        }

        public void Clock(ulong hz)
        {
            if(perMhz <= 0 || cpu == null)
            {
                return;
            }
            // Renode takes whole MIPS, so a core below 1 DMIPS (a 32 kHz clock) is too fast here. Rounded down: never faster than the chip.
            var mips = (uint)Math.Max(1, Math.Min(most, Math.Floor(perMhz * hz / 1e6 + 1e-6)));
            wanted = mips;
            machine.LocalTimeSource.ExecuteInNearestSyncedState(_ =>
            {
                if(cpu.PerformanceInMips != wanted)
                {
                    Change(state);   // what ran so far, at the old speed
                    cpu.PerformanceInMips = wanted;
                }
            });
        }

        public string Read()
        {
            Change(state);
            return $"power {(ulong)run} {sum[Light]} {sum[Deep]}";
        }

        private void OnWfi(bool inWfi)
        {
            if(state == Deep)   // the core is off: the hook of the power unit came first
            {
                return;
            }
            Change(!inWfi ? Awake : Sleeps() ? Light : Awake);
        }

        private bool Sleeps() => tells != 0 ? (machine.SystemBus.ReadDoubleWord(tells) & 1) != 0 : nrf ? (machine.SystemBus.ReadDoubleWord(HfclkStat) & 1) == 0 : (machine.SystemBus.ReadDoubleWord(ScbScr) & ScrSleepDeep) != 0;

        private void Change(int to)
        {
            var now = (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
            sum[state] += now - since;
            since = now;
            state = to;
            var n = cpu == null ? 0 : (ulong)cpu.ExecutedInstructions;
            if(n < last)   // the CPU starts from 0 at a reset
            {
                last = 0;
            }
            if(cpu != null)
            {
                run += (n - last) / (double)cpu.PerformanceInMips;
            }
            last = n;
        }

        private readonly IMachine machine;
        private readonly long[] sum = new long[3];
        private TranslationCPU cpu;
        private ulong last;
        private double run, perMhz;
        private uint most, wanted;
        private long since;
        private int state;
        private bool nrf;
        private ulong tells;

        private const int Awake = 0, Light = 1, Deep = 2;
        private const ulong ScbScr = 0xE000ED10, HfclkStat = 0x4000040C;
        private const uint ScrSleepDeep = 1u << 2;
    }
}
