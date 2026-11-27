// Simora: STM32F4 ADC1 (RM0383 chapter 11) for Renode, which has no F4 ADC. Loaded with
// `include @Stm32F4Adc.cs` and placed over ADC1 and its common registers:
//   adc1: Analog.SimoraStm32F4Adc @ sysbus 0x40012000
//       IRQ -> nvic@18
// Single, software-started regular conversions as STM32Cube's HAL does them: CR2.SWSTART converts the
// first channel of SQR3 at once (12, 10, 8 or 6 bit, right or left aligned), sets SR.EOC (and STRT), raises
// IRQ when CR1.EOCIE is set; reading DR clears EOC. Channel voltages come from the scenario
// (SetChannelVoltage); channel 17 is VREFINT (1.21 V), channel 16 the temperature sensor (25 C).
// Not modelled: scan and continuous sequences, injected channels, external triggers, DMA, watchdog.
using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Analog
{
    public class SimoraStm32F4Adc : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraStm32F4Adc(IMachine machine)
        {
            IRQ = new GPIO();
            Reset();
        }

        public GPIO IRQ { get; }
        public long Size => 0x400;
        public double Vdda { get; set; } = 3.3;

        public void SetChannelVoltage(int channel, double volts)
        {
            if(channel < 0 || channel >= volts_.Length)
            {
                this.Log(LogLevel.Warning, "no ADC channel {0}", channel);
                return;
            }
            volts_[channel] = volts;
        }

        public double GetChannelVoltage(int channel) => volts_[channel];

        public void Reset()
        {
            sr = cr1 = cr2 = smpr1 = smpr2 = sqr1 = sqr2 = sqr3 = dr = ccr = 0;
            Array.Clear(volts_, 0, volts_.Length);
            volts_[16] = 0.76;   // temperature sensor at 25 C (V25, datasheet typical)
            volts_[17] = 1.21;   // VREFINT typical
            IRQ.Unset();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0x00: return sr;
                case 0x04: return cr1;
                case 0x08: return cr2;
                case 0x0C: return smpr1;
                case 0x10: return smpr2;
                case 0x2C: return sqr1;
                case 0x30: return sqr2;
                case 0x34: return sqr3;
                case 0x4C:
                    sr &= ~EOC;
                    UpdateIrq();
                    return dr;
                case 0x300: return (sr & 0x3F);   // CSR: ADC1 flags
                case 0x304: return ccr;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0x00: sr &= value & 0x3F; UpdateIrq(); break;   // rc_w0
                case 0x04: cr1 = value; UpdateIrq(); break;
                case 0x08:
                    cr2 = value & ~SWSTART;
                    if((value & SWSTART) != 0 && (cr2 & ADON) != 0)
                    {
                        Convert();
                    }
                    break;
                case 0x0C: smpr1 = value; break;
                case 0x10: smpr2 = value; break;
                case 0x2C: sqr1 = value; break;
                case 0x30: sqr2 = value; break;
                case 0x34: sqr3 = value; break;
                case 0x304: ccr = value; break;
                default: break;
            }
        }

        private void Convert()
        {
            var channel = (int)(sqr3 & 0x1F);
            var bits = 12 - 2 * (int)((cr1 >> 24) & 3);   // RES: 12, 10, 8, 6 bit
            var max = (1u << bits) - 1;
            var v = (channel == 16 || channel == 17) && (ccr & (1u << 23)) == 0 ? 0.0 : volts_[channel];   // TSVREFE
            var raw = (uint)Math.Round(Math.Max(0.0, Math.Min(1.0, v / Vdda)) * max);
            dr = (cr2 & ALIGN) != 0 ? raw << (16 - bits) : raw;
            sr |= EOC | STRT;
            UpdateIrq();
        }

        private void UpdateIrq() => IRQ.Set((sr & EOC) != 0 && (cr1 & EOCIE) != 0);

        private const uint ADON = 1, ALIGN = 1u << 11, SWSTART = 1u << 30, EOC = 1u << 1, STRT = 1u << 4, EOCIE = 1u << 5;
        private uint sr, cr1, cr2, smpr1, smpr2, sqr1, sqr2, sqr3, dr, ccr;
        private readonly double[] volts_ = new double[19];
    }
}
