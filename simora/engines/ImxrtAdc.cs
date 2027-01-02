// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: i.MX RT1064 ADC1 and ADC2 for Renode. Renode 1.17's IMXRT_ADC stores a result in the data register numbered like
// the channel instead of the trigger's: software reads (always R0) are right on channel 0 only, and a conversion of
// channel 8 to 15 ends the simulation. renode.py loads this file with `include @ImxrtAdc.cs` and replaces both units:
//   adc1: Analog.SimoraImxrtAdc @ sysbus 0x400C4000
//       IRQ -> nvic@67
// Registers (NXP MIMXRT1064.h, ADC_Type): HC0..7 0x00 (ADCH bits 4:0, AIEN bit 7), HS 0x20 (COCO0), R0..7 0x24, CFG 0x44,
// GC 0x48 (CAL bit 7 ends at once, with COCO0 as its sign; with the hardware trigger on, CFG.ADTRG, it fails), GS 0x4C (CALF bit 1), CV 0x50, OFS 0x54, CAL 0x58. Writing HC0 with a channel 0..15 converts it at
// once (not with CFG.ADTRG: it waits for a trigger): R0 = volts / 3.3 V * full scale of CFG.MODE (8, 10 or 12 bit), limited to the range; COCO0 is set and reading R0
// clears it. ADCH = 31 stops. Channel voltages come from the scenario (SetChannelVoltage).
// Not modelled: conversion time, hardware triggers (HC1..7, ADC_ETC), continuous mode, averaging, compare, offset, DMA.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Analog
{
    public class SimoraImxrtAdc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraImxrtAdc(IMachine machine)
        {
            volts = new SimoraVolts(machine, 16);
            IRQ = new GPIO();
            Reset();
        }

        public GPIO IRQ { get; }

        public long Size => 0x5C;

        public void Reset()
        {
            Array.Clear(regs, 0, regs.Length);
            for(var i = 0; i < Triggers; i++)
            {
                regs[i] = Stopped;
            }
            regs[Cfg / 4] = 0x200;   // ADSTS = 2 (reference manual reset value)
            result = 0;
            done = false;
            IRQ.Set(false);
        }

        public void SetChannelVoltage(int channel, double value)
        {
            if(channel < 0 || channel >= volts.Length)
            {
                throw new ArgumentException("channel 0..15");
            }
            volts[channel] = value;
        }

        // A scenario's signal: the file simora/signals.py wrote (AnalogSignal.cs)
        public void SetChannelSignal(int channel, string path) => volts.Follow(channel, path);

        public double GetChannelVoltage(int channel) => volts[channel];

        public uint ReadDoubleWord(long offset)
        {
            if(offset == Hs)
            {
                return done ? 1u : 0u;
            }
            if(offset == R0)
            {
                done = false;
                UpdateIrq();
                return result;
            }
            return offset >= 0 && offset < Size ? regs[offset / 4] : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset < 0 || offset >= Size || (offset >= Hs && offset < Cfg))
            {
                return;   // HS and the results are read only
            }
            if(offset == Gs)
            {
                regs[offset / 4] &= ~(value & Calf);      // write 1 to clear
                return;
            }
            if(offset == Gc && (value & GcCal) != 0)
            {
                value &= ~GcCal;
                if((regs[Cfg / 4] & Adtrg) != 0) { regs[Gs / 4] |= Calf; } else { result = 0; done = true; }
            }
            regs[offset / 4] = value;
            if(offset == 0)
            {
                Convert();
            }
        }

        private void Convert()
        {
            var channel = regs[0] & 0x1F;
            done = false;
            if((regs[Cfg / 4] & Adtrg) != 0 && channel != Stopped)
            {
                this.Log(LogLevel.Warning, "a conversion waits for a hardware trigger (CFG.ADTRG), which is not modelled");
            }
            else if(channel < volts.Length)
            {
                var mode = (regs[Cfg / 4] >> 2) & 3;
                var full = mode == 0 ? 255 : mode == 1 ? 1023 : 4095;
                result = (uint)Math.Max(0, Math.Min(full, Math.Round(volts[(int)channel] / Vref * full)));
                done = true;
            }
            else if(channel != Stopped)
            {
                this.Log(LogLevel.Warning, "ADCH = {0} is not modelled (channels 0..15)", channel);
            }
            UpdateIrq();
        }

        private void UpdateIrq() => IRQ.Set(done && (regs[0] & Aien) != 0);

        private const int Triggers = 8;
        private const uint Stopped = 0x1F, Aien = 1u << 7, GcCal = 1u << 7, Calf = 1u << 1, Adtrg = 1u << 13;
        private const long Hs = 0x20, R0 = 0x24, Cfg = 0x44, Gc = 0x48, Gs = 0x4C;
        private const double Vref = 3.3;
        private readonly uint[] regs = new uint[0x5C / 4];
        private readonly SimoraVolts volts;
        private uint result;
        private bool done;
    }
}
