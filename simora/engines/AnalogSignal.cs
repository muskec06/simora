// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: the voltages on an ADC's channels, constant or following a signal (simora/signals.py). A signal comes in a file of doubles:
// offset (V), start (virtual ns), salt, samples per second, scale, repeat, how many tones, samples and noise values; then the tones
// (amplitude, rad/s, phase), the samples and the noise table. QEMU reads the same file (patch 0023).
// renode.py appends this text to every model that uses it: Renode does not find a class of another included file once that file comes from
// its compiler cache.
namespace Antmicro.Renode.Peripherals.Analog
{
    using System;
    using System.IO;
    using Antmicro.Renode.Core;
    using Antmicro.Renode.Exceptions;

    internal class SimoraVolts
    {
        public SimoraVolts(IMachine machine, int channels)
        {
            this.machine = machine;
            level = new double[channels];
            signal = new double[channels][];
        }

        public int Length => level.Length;

        // The time of the conversion in ns of virtual time where the ADC knows it better than the clock, which moves on in steps; -1: now.
        public double When { get; set; } = -1;

        public double Now => machine.LocalTimeSource.ElapsedVirtualTime.TotalMicroseconds * 1000.0;

        public double this[int channel]
        {
            get => signal[channel] == null ? level[channel] : Value(signal[channel], When >= 0 ? When : Now);
            set { level[channel] = value; signal[channel] = null; }
        }

        public void Follow(int channel, string path)
        {
            var bytes = File.ReadAllBytes(path);
            var d = new double[bytes.Length / 8];
            Buffer.BlockCopy(bytes, 0, d, 0, d.Length * 8);
            if(channel < 0 || channel >= level.Length || d.Length < 9 || d.Length != 9 + 3 * (int)d[6] + (int)d[7] + (int)d[8])
            {
                throw new RecoverableException("not a signal of Simora, or no such ADC channel");
            }
            signal[channel] = d;
        }

        public bool Moves(int channel) => signal[channel] != null;

        public void Clear() => Array.Clear(level, 0, level.Length);

        private static double Value(double[] d, double ns)
        {
            var rel = (long)Math.Round(ns - d[1]);
            int tones = (int)d[6], samples = (int)d[7], noise = (int)d[8], at = 9;
            double t = rel / 1e9, v = d[0];
            for(var i = 0; i < tones; i++, at += 3)
            {
                v += d[at] * Math.Sin(d[at + 1] * t + d[at + 2]);
            }
            if(samples > 0)
            {
                var i = Math.Max((long)(t * d[3] + 1e-6), 0);
                v += d[4] * d[at + (int)(d[5] != 0 ? i % samples : Math.Min(i, samples - 1))];
            }
            if(noise > 0)
            {
                unchecked
                {
                    var z = (ulong)rel + 0x9E3779B97F4A7C15UL * ((ulong)d[2] + 1);
                    z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9UL;
                    z = (z ^ z >> 27) * 0x94D049BB133111EBUL;
                    v += d[at + samples + (int)((z ^ z >> 31) & (ulong)(noise - 1))];
                }
            }
            return Math.Max(0.0, Math.Min(3.6, v));
        }

        private readonly IMachine machine;
        private readonly double[] level;
        private readonly double[][] signal;
    }
}
