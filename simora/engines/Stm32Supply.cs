// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
//
// VDD of an STM32, loaded with the first `supply` step: the programmable voltage detector (PVDE, its level and PVDO in the PWR unit, EXTI line 16,
// which rises when VDD falls below the level) and the power-down reset, which holds the chip and leaves the flags of a power-on in RCC.
// Levels are the data sheets' typical ones (tables "Embedded reset and power control block characteristics"): DS5319 (F103), DS10314 (F411),
// DS9716 (F401), DS10693 (F446), DS11532 (F767), DS10198 (L476), DS12232 (G071), DS12288 (G474), DS12110 (H743), and that of the C071, which has no PVD.
// Left out: the brown-out levels of the option bytes (as delivered they are off, or the power-down level), filter and start-up times, the analog
// detectors (PVM, AVD), PVD_IN. RAM keeps what it held: the steps end at 1.5 V.
using System;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SimoraStm32Supply : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32Supply(IMachine machine, string family)
        {
            this.machine = machine;
            switch(family)
            {
            case "f1": down = 1.88; up = 1.92; lowest = 2.0; falling = F1Falling; rising = F1Rising; break;
            case "f4": case "f7": down = 1.68; up = 1.72; lowest = 1.7; falling = F4Falling; rising = F4Rising; break;
            case "f411": down = 1.68; up = 1.72; lowest = 1.7; falling = (double[])F4Falling.Clone(); falling[5] = 2.82; rising = F4Rising; break;
            case "h7": down = 1.62; up = 1.67; lowest = 1.62; falling = H7Falling; rising = H7Rising; flag = 1u << 4; break;
            case "l4": case "g4": down = 1.64; up = 1.66; lowest = 1.71; falling = L4Falling; rising = L4Rising; break;
            case "g0": down = 1.64; up = 1.66; lowest = 1.7; falling = G0Falling; rising = G0Rising; twoLevels = true; break;
            case "c0": down = 1.92; up = 1.94; lowest = 2.0; break;
            default: throw new ArgumentException("no supply levels for the family " + family);
            }
            lowPower = family == "l4" || family == "g4" || twoLevels;      // CR2 and SR2; the others: CR (CR1) and CSR (CSR1)
            if(lowPower) { flag = 1u << 11; }
        }

        public long Size => 4;
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }

        // After it is loaded, and again after a snapshot, which has no hooks.
        public void Attach()
        {
            if(falling != null && machine.TryGetByName("sysbus.pwr", out IBusPeripheral pwr))
            {
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(pwr, (v, off) => off == (lowPower ? 0x14 : 0x04) && below ? v | flag : v);
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(pwr, (v, off) => { if(off == Control) { control = v; Compare(); } return v; });
                control = ((IDoubleWordPeripheral)pwr).ReadDoubleWord(Control);
            }
            machine.MachineReset += _ => Hold();
            Compare();
        }

        public void Supply(double volts)
        {
            vdd = volts;
            if(held)
            {
                if(vdd < up) { return; }
                held = false;
                Hold();
            }
            else if(vdd < down)
            {
                held = true;
                this.Log(LogLevel.Warning, "Simora: VDD is {0} V: the power-down reset holds the chip", vdd);
                if(machine.TryGetByName("sysbus.iwdg", out IPeripheral iwdg)) { ((dynamic)iwdg).PowerOn(); }
                Hold();
                machine.RequestReset();
                return;
            }
            else if(vdd < lowest) { this.Log(LogLevel.Warning, "Simora: VDD is {0} V, this chip is specified from {1} V", vdd, lowest); }
            Compare();
        }

        public void Reset()                                 // PVDE goes with the reset; VDD stays
        {
            control = 0;
            Compare();
        }

        private void Compare()
        {
            if(falling == null) { return; }
            var on = (control & (lowPower ? 1u : 1u << 4)) != 0;
            var low = control >> (lowPower ? 1 : 5) & 7;
            var high = twoLevels ? control >> 4 & 7 : low;
            if(on && (low >= falling.Length || high >= rising.Length))
            {
                this.Log(LogLevel.Warning, "Simora: the PVD compares PVD_IN with VREFINT at level 7, which is not modelled");
                on = false;
            }
            var now = on && vdd < (below ? rising[high] : falling[low]);
            if(now == below) { return; }
            below = now;
            if(machine.TryGetByName("sysbus.exti", out IPeripheral exti)) { ((IGPIOReceiver)exti).OnGPIO(16, now); }
        }

        private void Hold()
        {
            foreach(var c in machine.SystemBus.GetCPUs().OfType<TranslationCPU>()) { if(c.IsHalted != held) { c.IsHalted = held; } }
        }

        private long Control { get { return lowPower ? 4 : 0; } }

        private readonly IMachine machine;
        private readonly double down, up, lowest;
        private readonly double[] falling, rising;
        private readonly bool lowPower, twoLevels;
        private readonly uint flag = 1u << 2;
        private uint control;
        private double vdd = 3.3;
        private bool below, held;

        private static readonly double[] F1Falling = { 2.08, 2.18, 2.28, 2.38, 2.48, 2.58, 2.68, 2.78 }, F1Rising = { 2.18, 2.28, 2.38, 2.48, 2.58, 2.68, 2.78, 2.88 };
        private static readonly double[] F4Falling = { 2.04, 2.19, 2.35, 2.51, 2.66, 2.84, 2.93, 3.03 }, F4Rising = { 2.14, 2.30, 2.45, 2.60, 2.76, 2.93, 3.03, 3.14 };
        private static readonly double[] H7Falling = { 1.86, 2.01, 2.15, 2.31, 2.45, 2.61, 2.76 }, H7Rising = { 1.96, 2.10, 2.26, 2.41, 2.56, 2.71, 2.86 };
        private static readonly double[] L4Falling = { 2.05, 2.20, 2.36, 2.52, 2.64, 2.81, 2.90 }, L4Rising = { 2.15, 2.31, 2.46, 2.61, 2.74, 2.91, 2.98 };
        private static readonly double[] G0Falling = { 2.05, 2.20, 2.36, 2.52, 2.64, 2.81, 2.91 }, G0Rising = { 2.15, 2.30, 2.46, 2.62, 2.74, 2.91, 3.01 };
    }
}
