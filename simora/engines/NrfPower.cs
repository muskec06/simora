// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the nRF52840's POWER and CLOCK registers, flash controller and factory information for Renode, from the nRF52840
// Product Specification v1.1 (chapters 4.3 NVMC, 4.4 FICR, 5.3 POWER, 5.4 CLOCK). Renode has CLOCK without POWER and
// neither of the others. renode.py loads this file with `include @NrfPower.cs`, puts into the platform
//   clock: Miscellaneous.SimoraNrfPower @ sysbus 0x40000000
//       -> nvic@0
//   nvmc: Miscellaneous.SimoraNrfNvmc @ sysbus 0x4001E000
//   ficr: Miscellaneous.SimoraNrfInfo @ sysbus 0x10000000
// and calls `sysbus.clock Attach` once the platform is loaded.
//
// POWER: RESETREAS (watchdog, soft reset, wake by DETECT; bits add up until written 1), GPREGRET and GPREGRET2 (kept
// through a soft reset and System OFF, cleared by the watchdog reset: table 5.3.6.8), SYSTEMOFF (the CPU stops; a pin with
// SENSE wakes it as a reset; RAM sections without RETENTION are overwritten with 0xDEADBEEF, "not retained").
// CLOCK: HFXO 195 us power-up + HFXODEBOUNCE x 16 us, LFXO 0.25 s, LFRC 1 ms until the STARTED event. The RTCs do not
// wait for the LFCLK. NVMC: page erase 85 ms, all 169 ms, READY meanwhile 0; a CPU that runs
// from flash stands still for that time.
// The step `supply` (5.3.1.6, 5.3.6.6, normal voltage mode): POFWARN below POFCON's threshold, back 50 mV above it (typical), and below 1.6 V (typical)
// the brownout reset, which holds the chip and leaves RESETREAS empty. While the comparator is on and sees VDD too low the NVMC writes nothing.
// GPIOTE: Renode does not sample the pin when a channel becomes an input, so its first falling edge was lost: Attach puts
// the level in OUTINIT (ignored in event mode on the chip), which Renode uses as the last level.
// Not modelled: flash writes (plain memory writes, not checked: no WEN, no AND with the old bits, no 41 us), partial
// erase, a watchdog that runs on through a soft reset, RAM lost by a watchdog reset, wake by LPCOMP, NFC or USB, DC/DC, RAM power in System ON.
using System;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.GPIOPort;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraNrfPower : IDoubleWordPeripheral, IKnownSize, INRFEventProvider
    {
        public SimoraNrfPower(IMachine machine)
        {
            this.machine = machine;
            IRQ = new GPIO();
            hf = new LimitTimer(machine.ClockSource, 1000000, this, "simora-nrf-hfxo", 1, Direction.Descending,
                                false, WorkMode.OneShot, true, false, 1);
            lf = new LimitTimer(machine.ClockSource, 1000000, this, "simora-nrf-lfclk", 1, Direction.Descending,
                                false, WorkMode.OneShot, true, false, 1);
            hf.LimitReached += HfStarted;
            lf.LimitReached += LfStarted;
            for(var i = 0; i < ram.Length; i++)
            {
                ram[i] = 0xFFFF;
            }
            Reset();
        }

        public long Size { get { return 0x1000; } }
        public GPIO IRQ { get; private set; }
        public event Action<uint> EventTriggered;

        public void Attach()
        {
            machine.TryGetByName("sysbus.gpio0", out ports[0]);
            machine.TryGetByName("sysbus.gpio1", out ports[1]);
            foreach(var p in ports.Where(x => x != null))
            {
                p.Detect += Detect;
            }
            if(machine.TryGetByName("sysbus.wdt", out LimitTimer wdt))
            {
                wdt.LimitReached += () => Leaving(Dog);
            }
            machine.MachineReset += _ => Hold();
            Watch();
        }

        public void Watch()                                 // again after a snapshot, which has no hooks
        {
            if(machine.TryGetByName("sysbus.nvic", out IBusPeripheral nvic))
            {
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(nvic, (v, off) =>
                {
                    if(off == 0xD0C && (v >> 16) == 0x05FA && (v & 4) != 0)      // AIRCR.SYSRESETREQ
                    {
                        Leaving(Sreq);
                    }
                    return v;
                });
            }
            if(machine.TryGetByName("sysbus.gpiote", out IBusPeripheral gpiote))
            {
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(gpiote, (v, off) =>
                {
                    if(off < 0x510 || off >= 0x530 || (v & 3) != 1)
                    {
                        return v;
                    }
                    var port = ports[v >> 13 & 1];
                    var high = port != null && port.Pins[(int)(v >> 8 & 31)].InputValue;
                    return high ? v | 1u << 20 : v & ~(1u << 20);
                });
            }
        }

        public void Supply(double volts)
        {
            vdd = volts;
            if(held)
            {
                if(vdd >= Brown) { held = false; Hold(); }
            }
            else if(vdd < Brown)
            {
                held = true;
                this.Log(LogLevel.Warning, "Simora: VDD is {0} V: the brownout reset holds the chip", vdd);
                Leaving(Brownout);
                Hold();
                machine.RequestReset();
                return;
            }
            else if(vdd < 1.7) { this.Log(LogLevel.Warning, "Simora: VDD is {0} V, this chip is specified from 1.7 V", vdd); }
            Compare(false);
        }

        public bool TooLow { get { return low; } }          // the comparator keeps the NVMC from writing

        private void Compare(bool anew)
        {
            var setting = regs[0x510 / 4] >> 1 & 15;
            var level = 1.7 + 0.1 * ((int)setting - 4);
            var now = (regs[0x510 / 4] & 1) != 0 && setting > 3 && vdd < level - 1e-6 + (low ? 0.05 : 0);
            var warn = now && (anew || !low);
            if(now != low)
            {
                low = now;
                if(machine.TryGetByName("sysbus.nvmc", out SimoraNrfNvmc nvmc)) { nvmc.Guard(); }
            }
            if(warn) { Raise(2); }
        }

        private void Hold()                                 // the CPU stands still while the supply keeps the chip in reset
        {
            foreach(var c in machine.SystemBus.GetCPUs().OfType<TranslationCPU>()) { if(!off && c.IsHalted != held) { c.IsHalted = held; } }
        }

        public void Reset()
        {
            hf.Enabled = lf.Enabled = false;
            hfOn = lfOn = off = false;
            events = inten = 0;
            Array.Clear(regs, 0, regs.Length);
            regs[0x528 / 4] = 0x10;                      // HFXODEBOUNCE
            regs[0x578 / 4] = 0;
            low = false;                                // POFCON is 0 again
            resetReason = reason == Brownout ? 0 : resetReason | reason;
            if(reason == Dog || reason == Brownout)
            {
                gpregret[0] = gpregret[1] = 0;
                for(var i = 0; i < ram.Length; i++)
                {
                    ram[i] = 0xFFFF;
                }
            }
            reason = 0;
            IRQ.Unset();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x100 && offset < 0x180)
            {
                return events >> (int)((offset - 0x100) / 4) & 1;
            }
            if(offset >= 0x900 && offset < 0x990)
            {
                return offset % 16 == 0 ? ram[(offset - 0x900) / 16] : 0;
            }
            switch(offset)
            {
            case 0x304: case 0x308: return inten;
            case 0x400: return resetReason;
            case 0x408: return hfOn || hf.Enabled ? 1u : 0;            // HFCLKRUN
            case 0x40C: return 1u << 16 | (hfOn ? 1u : 0);             // HFCLKSTAT: running, from the crystal or not
            case 0x414: return lfOn || lf.Enabled ? 1u : 0;
            case 0x418: return lfOn ? 1u << 16 | lfSource : 0;   // the source that runs, not the one that starts
            case 0x51C: return gpregret[0];
            case 0x520: return gpregret[1];
            default: return offset >= 0x200 && offset < Size ? regs[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 0x100)
            {
                if((value & 1) != 0)
                {
                    Task(offset);
                }
                return;
            }
            if(offset < 0x180)
            {
                var bit = 1u << (int)((offset - 0x100) / 4);
                events = value == 0 ? events & ~bit : events | bit;
                UpdateIrq();
                return;
            }
            if(offset >= 0x900 && offset < 0x990)
            {
                var r = ram[(offset - 0x900) / 16];
                ram[(offset - 0x900) / 16] = offset % 16 == 0 ? value : offset % 16 == 4 ? r | value : offset % 16 == 8 ? r & ~value : r;
                return;
            }
            switch(offset)
            {
            case 0x304: inten |= value; UpdateIrq(); break;
            case 0x308: inten &= ~value; UpdateIrq(); break;
            case 0x400: resetReason &= ~value; break;
            case 0x408: case 0x40C: case 0x414: case 0x418: case 0x41C: case 0x438: case 0x640: break;
            case 0x500:
                if((value & 1) != 0)
                {
                    SystemOff();
                }
                break;
            case 0x51C: gpregret[0] = value & 0xFF; break;
            case 0x520: gpregret[1] = value & 0xFF; break;
            case 0x510: regs[0x510 / 4] = value; Compare(true); break;
            default:
                if(offset < Size)
                {
                    regs[offset / 4] = value;
                }
                break;
            }
        }

        private void Task(long offset)
        {
            switch(offset)
            {
            case 0x00:
                if(!hfOn && !hf.Enabled)
                {
                    After(hf, 195 + 16 * (regs[0x528 / 4] & 0xFF));
                }
                break;
            case 0x04: hf.Enabled = false; hfOn = false; break;
            case 0x08:
                if(!lf.Enabled && (!lfOn || lfSource != (regs[0x518 / 4] & 3)))   // or from the RC to the crystal while it runs, as Zephyr does
                {
                    regs[0x41C / 4] = regs[0x518 / 4] & 3;               // LFCLKSRCCOPY
                    After(lf, regs[0x41C / 4] == 1 ? 250000u : regs[0x41C / 4] == 0 ? 1000u : 1u);
                }
                break;
            case 0x0C: lf.Enabled = false; lfOn = false; break;
            case 0x10:
                if(hfOn)
                {
                    Raise(3);                                            // DONE
                }
                else
                {
                    this.Log(LogLevel.Warning, "TASKS_CAL without the HFXO running: no calibration");
                }
                break;
            }
        }

        private void HfStarted()
        {
            hf.Enabled = false;
            hfOn = true;
            Raise(0);
        }

        private void LfStarted()
        {
            lf.Enabled = false;
            lfOn = true;
            lfSource = regs[0x41C / 4];
            Raise(1);
        }

        private void SystemOff()
        {
            this.Log(LogLevel.Info, "System OFF entered");
            if(machine.TryGetByName("sysbus.powerTime", out IGPIOReceiver power))
            {
                power.OnGPIO(0, true);   // PowerTime.cs: the core is off until the reset
            }
            off = true;
            foreach(var c in machine.SystemBus.GetCPUs().OfType<TranslationCPU>())
            {
                c.IsHalted = true;
            }
            if(ports.Any(p => p != null && p.Pins.Any(x => x.IsSensing)))
            {
                Detect();                                                // a pin is at its wake level already
            }
        }

        private void Detect()
        {
            if(!off)
            {
                return;
            }
            off = false;
            this.Log(LogLevel.Info, "System OFF left by a pin: reset");
            Leaving(Off);
            var lost = Enumerable.Repeat(new byte[] { 0xEF, 0xBE, 0xAD, 0xDE }, 1024).SelectMany(x => x).ToArray();
            for(var a = 0u; a < 0x40000; a += 0x1000)                    // slaves 0..7: 2 x 4 kB, slave 8: 6 x 32 kB
            {
                var slave = a < 0x10000 ? a / 0x2000 : 8;
                var section = a < 0x10000 ? a / 0x1000 % 2 : (a - 0x10000) / 0x8000;
                if((ram[slave] >> (int)(16 + section) & 1) == 0)
                {
                    machine.SystemBus.WriteBytes(lost, 0x20000000 + a);
                }
            }
            machine.RequestReset();
        }

        // Renode's ports forget with the machine reset what the outside drives: Leaving keeps it, `Restore` (in the
        // machine's reset macro) drives it again. Otherwise a pin held high reads as open and its falling edge is lost.
        private void Leaving(uint why)
        {
            reason = why;
            for(var p = 0; p < 2; p++)
            {
                for(var i = 0; i < 32; i++)
                {
                    var pin = ports[p] == null ? null : ports[p].Pins.ElementAtOrDefault(i);
                    levels[32 * p + i] = (byte)(pin == null || !Field(pin, "everSet") ? 0
                        : (pin.Direction == NRF52840_GPIO.PinDirection.Input ? pin.InputValue : Field(pin, "bufferedInputValue")) ? 2 : 1);
                }
            }
        }

        public void Restore()
        {
            for(var p = 0; p < 2; p++)
            {
                for(var i = 0; i < 32; i++)
                {
                    if(levels[32 * p + i] != 0)
                    {
                        ports[p].OnGPIO(i, levels[32 * p + i] == 2);
                    }
                    levels[32 * p + i] = 0;
                }
            }
        }

        private static bool Field(NRF52840_GPIO.Pin pin, string name)
        {
            return (bool)typeof(NRF52840_GPIO.Pin).GetField(name, BindingFlags.NonPublic | BindingFlags.Instance).GetValue(pin);
        }

        private static void After(LimitTimer timer, uint us)
        {
            timer.Limit = us;
            timer.ResetValue();
            timer.Enabled = true;
        }

        private void Raise(int bit)
        {
            events |= 1u << bit;
            UpdateIrq();
            EventTriggered?.Invoke((uint)(0x100 + 4 * bit));
        }

        private void UpdateIrq()
        {
            IRQ.Set((events & inten) != 0);
        }

        private const uint Dog = 1u << 1, Sreq = 1u << 2, Off = 1u << 16, Brownout = 1u << 31;       // the last has no bit in the register
        private const double Brown = 1.6;
        private double vdd = 3.3;
        private bool low, held;

        private readonly IMachine machine;
        private readonly LimitTimer hf, lf;
        private readonly NRF52840_GPIO[] ports = new NRF52840_GPIO[2];
        private readonly byte[] levels = new byte[64];   // 0 not set, 1 low, 2 high (a bool?[,] makes a snapshot that cannot be loaded)
        private readonly uint[] regs = new uint[0x400];
        private readonly uint[] ram = new uint[9];
        private readonly uint[] gpregret = new uint[2];
        private uint events, inten, resetReason, reason;
        private bool hfOn, lfOn, off;
        private uint lfSource;
    }

    // Flash and UICR erase. Page size 4 kB, 1 MB.
    public class SimoraNrfNvmc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNrfNvmc(IMachine machine)
        {
            this.machine = machine;
            busy = new LimitTimer(machine.ClockSource, 1000000, this, "simora-nrf-nvmc", 1, Direction.Descending,
                                  false, WorkMode.OneShot, true, false, 1);
            busy.LimitReached += () =>
            {
                busy.Enabled = false;
                if(stalled != null)
                {
                    stalled.IsHalted = false;
                    stalled = null;
                }
            };
        }

        public long Size { get { return 0x1000; } }

        public void Reset()
        {
            busy.Enabled = false;
            stalled = null;
            config = icache = 0;
            Guard();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x400: case 0x408: return busy.Enabled ? 0u : 1;        // READY, READYNEXT
            case 0x504: return config;
            case 0x540: return icache;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x504: config = value & 3; Guard(); break;
            case 0x540: icache = value & 0x101; break;
            case 0x508: case 0x510: Erase(value & ~0xFFFu, 0x1000, 85000); break;
            case 0x50C:
                if((value & 1) != 0 && Erase(0, 0x100000, 169000))
                {
                    EraseUicr();
                }
                break;
            case 0x514:
                if((value & 1) != 0 && Erase(0, 0, 85000))
                {
                    EraseUicr();
                }
                break;
            case 0x518: this.Log(LogLevel.Error, "ERASEPAGEPARTIAL is not modelled"); break;
            }
        }

        // Flash is memory that the CPU writes directly: what it writes while the power-fail comparator forbids it is put back at the end.
        public void Guard()
        {
            var shut = config == 1 && machine.TryGetByName("sysbus.clock", out SimoraNrfPower power) && power.TooLow;
            if(shut == (kept != null)) { return; }
            if(shut) { kept = machine.SystemBus.ReadBytes(0, 0x100000); return; }
            var now = machine.SystemBus.ReadBytes(0, 0x100000);
            if(!now.SequenceEqual(kept))
            {
                this.Log(LogLevel.Warning, "Simora: a flash write was lost: VDD is below the power-fail comparator's threshold (POFCON), and the NVMC writes nothing then");
                machine.SystemBus.WriteBytes(kept, 0);
            }
            kept = null;
        }

        private bool Erase(uint address, int length, uint us)
        {
            if(machine.TryGetByName("sysbus.clock", out SimoraNrfPower power) && power.TooLow)
            {
                this.Log(LogLevel.Warning, "Simora: a flash erase was lost: VDD is below the power-fail comparator's threshold (POFCON)");
                return false;
            }
            if(config != 2 || busy.Enabled || address + (ulong)length > 0x100000)
            {
                this.Log(LogLevel.Error, config != 2 ? "erase without CONFIG.WEN = Een" : busy.Enabled ? "erase while busy" : "erase outside the flash");
                return false;
            }
            if(length > 0)
            {
                machine.SystemBus.WriteBytes(Enumerable.Repeat((byte)0xFF, length).ToArray(), address);
                this.Log(LogLevel.Info, "flash erase 0x{0:X8} 0x{1:X}", address, length);   // counted by simora/flashwear.py
                if(machine.TryGetByName("sysbus.flashKeep", out IDoubleWordPeripheral keep))   // a power cut is waiting for an erase (FlashKeep.cs)
                {
                    keep.WriteDoubleWord(0, (uint)length);
                    keep.WriteDoubleWord(4, (uint)address);
                }
            }
            busy.Limit = us;
            busy.ResetValue();
            busy.Enabled = true;
            if(machine.SystemBus.TryGetCurrentCPU(out var cpu) && cpu is TranslationCPU c && c.PC.RawValue < 0x100000)
            {
                stalled = c;                                             // it runs from flash: it stands still meanwhile
                c.IsHalted = true;
            }
            return true;
        }

        private void EraseUicr()
        {
            if(machine.TryGetByName("sysbus.ficr", out SimoraNrfInfo info))
            {
                info.EraseUicr();
            }
        }

        private readonly IMachine machine;
        private readonly LimitTimer busy;
        private uint config, icache;
        private byte[] kept;
        private TranslationCPU stalled;
    }

    // FICR (0x10000000, read only; values of a QIAA part, the device id is Simora's) and UICR (0x10001000, erased).
    public class SimoraNrfInfo : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraNrfInfo()
        {
            EraseUicr();
        }

        public long Size { get { return 0x2000; } }
        public void Reset() { }                                          // both keep their content

        public void EraseUicr()
        {
            for(var i = 0; i < uicr.Length; i++)
            {
                uicr[i] = 0xFFFFFFFF;
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x1000)
            {
                return offset < 0x2000 ? uicr[(offset - 0x1000) / 4] : 0;
            }
            switch(offset)
            {
            case 0x010: return 0x1000;                                   // CODEPAGESIZE, CODESIZE
            case 0x014: return 0x100;
            case 0x060: return 0x53494D4F;                               // DEVICEID
            case 0x064: return 0x52413834;
            case 0x0A0: return 1;                                        // DEVICEADDRTYPE: random
            case 0x0A4: return 0xAABBCCDD;
            case 0x0A8: return 0x0000EEFF;
            case 0x100: return 0x52840;                                  // INFO.PART, PACKAGE (QI), RAM and FLASH in kB
            case 0x108: return 0x2004;
            case 0x10C: return 0x100;
            case 0x110: return 0x400;
            default: return 0xFFFFFFFF;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x1000 && offset < 0x2000)
            {
                uicr[(offset - 0x1000) / 4] &= value;                    // programming clears bits only
            }
        }

        private readonly uint[] uicr = new uint[0x400];
    }
}
