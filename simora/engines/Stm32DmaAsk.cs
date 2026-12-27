// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: how a peripheral of Simora tells the two STM32 DMA models that it asks for an item. renode.py adds this text to Stm32F4Dma.cs and
// Stm32ChannelDma.cs (no `using` here). The I2C units and the timers have, found by name as each file is an assembly of its own:
//   bool DmaAsks(bool toPeripheral, long offset)   does the register there want (or have) an item now? A yes is good for one item
//   void DmaLast()                                 the next item is the stream's last one: the EOT signal, with which the I2C refuses the byte after it
// For other peripherals the DMA reads the request from their registers.
namespace Antmicro.Renode.Peripherals.DMA
{
    internal static class SimoraDmaAsk
    {
        // null: this peripheral has no say of its own
        public static bool? Asks(Antmicro.Renode.Core.IMachine machine, uint address, bool toPeripheral)
        {
            var user = machine.SystemBus.WhatPeripheralIsAt(address);
            var method = user?.GetType().GetMethod("DmaAsks", new[] { typeof(bool), typeof(long) });
            return method == null ? (bool?)null : (bool)method.Invoke(user, new object[] { toPeripheral, (long)(address & 0x3FF) });
        }

        public static void Last(Antmicro.Renode.Core.IMachine machine, uint address)
        {
            var user = machine.SystemBus.WhatPeripheralIsAt(address);
            user?.GetType().GetMethod("DmaLast", System.Type.EmptyTypes)?.Invoke(user, null);
        }

        // The SPI units with a FIFO (F7, L4, G0, G4, C0: CR2.DS) take two bytes in a 16- or 32-bit access of DR while the frame is 8 bits or less, which ST's
        // HAL uses for all but the last byte; Renode's STM32SPI moves one. The older units have no DS: it is 0 there and nothing changes.
        public static void PackSpi(Antmicro.Renode.Core.IMachine machine, uint[] spis)
        {
            foreach(var at in spis)
            {
                var spi = machine.SystemBus.WhatPeripheralIsAt(at) as Antmicro.Renode.Peripherals.Bus.IBusPeripheral;
                if(spi == null || spi.GetType().Name != "STM32SPI")
                {
                    continue;
                }
                var unit = (Antmicro.Renode.Peripherals.Bus.IBytePeripheral)spi;
                var status = (Antmicro.Renode.Peripherals.Bus.IDoubleWordPeripheral)spi;
                var cr2 = 0u;   // DS and FRXTH, which the stock model does not keep: a read-modify-write of CR2 lost them
                System.Action<long, uint> frame = (offset, value) => { if(offset == 0x04) { cr2 = value & 0x1F00; } };
                System.Func<bool> packed = () => (cr2 >> 8 & 0xF) >= 3 && (cr2 >> 8 & 0xF) <= 7;
                // SR.FRLVL, with which the HAL empties the FIFO; RXNE with FRXTH = 0 comes with the second byte
                System.Func<uint, uint> level = value =>
                {
                    var bytes = Received(spi) ?? (int)(value & 1);
                    return (bytes == 1 && (cr2 & 0x1000) == 0 ? value & ~1u : value) | (uint)System.Math.Min(bytes, 3) << 9;
                };
                System.Func<long, uint, uint> second = (offset, value) =>
                    offset == 0x0C && packed() && (status.ReadDoubleWord(0x08) & 1) != 0 ? value & 0xFF | (uint)unit.ReadByte(offset) << 8 : value;
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(spi, (value, offset) => offset == 0x04 ? value | cr2
                    : offset == 0x08 && packed() ? level(value) : second(offset, value));
                System.Func<long, uint, uint> first = (offset, value) =>
                {
                    frame(offset, value);
                    if(offset != 0x0C || !packed()) { return value; }
                    unit.WriteByte(offset, (byte)value);
                    return value >> 8 & 0xFF;
                };
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(spi, (value, offset) => first(offset, value));
                machine.SystemBus.SetHookBeforePeripheralWrite<ushort>(spi, (value, offset) => (ushort)first(offset, value));
                machine.SystemBus.SetHookAfterPeripheralRead<ushort>(spi, (value, offset) => (ushort)second(offset, value));
            }
        }

        // The bytes in the unit's receive buffer. Looked up by name each time: a snapshot takes what a hook holds on to, and it cannot take a PropertyInfo.
        private static int? Received(object spi)
        {
            var fifo = spi.GetType().GetField("receiveBuffer", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)?.GetValue(spi);
            return (int?)fifo?.GetType().GetProperty("Count")?.GetValue(fifo);
        }

        // Renode's STM32_UART (F1, F4, L1) does not keep CR3.DMAT (bit 7), so a transmission by DMA never began. A hook keeps it.
        public static void KeepDmat(Antmicro.Renode.Core.IMachine machine, uint[] uarts)
        {
            foreach(var at in uarts)
            {
                var found = machine.SystemBus.WhatPeripheralIsAt(at) as Antmicro.Renode.Peripherals.Bus.IBusPeripheral;
                if(found == null || found.GetType().Name != "STM32_UART")
                {
                    continue;
                }
                var dmat = 0u;
                machine.SystemBus.SetHookBeforePeripheralWrite<uint>(found, (value, offset) =>
                {
                    if(offset == 0x14) { dmat = value & 0x80; }
                    return value;
                });
                machine.SystemBus.SetHookAfterPeripheralRead<uint>(found, (value, offset) => offset == 0x14 ? value | dmat : value);
            }
        }
    }
}
