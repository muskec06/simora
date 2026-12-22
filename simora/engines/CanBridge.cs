// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a bridge between a Renode CAN controller (ICAN, e.g. STMCAN) and the runner's CAN service
// (services/can.py) over TCP. renode.py loads this file with `include @CanBridge.cs`, adds
//   tzcan: CAN.SimoraCanBridge @ sysbus <0x5F000000, +0x10>
// (an address nothing uses: the monitor needs a named peripheral) and calls `sysbus.tzcan Attach "sysbus.can1" <port>`.
// Frames the controller sends go to the service; frames from the service are given to the controller as if
// another node had sent them. Wire format, both ways, 16 bytes: can_id (u32 LE; bit 31 = 29-bit id, bit 30 =
// remote frame), dlc, 3 zero bytes, 8 data bytes. Every frame counts as acknowledged (as in STMCAN).
using System;
using System.Net.Sockets;
using System.Threading;
using Antmicro.Migrant;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Core.CAN;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.CAN
{
    public class SimoraCanBridge : IDoubleWordPeripheral, IKnownSize
    {
        public SimoraCanBridge(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 0x10;
        public void Reset() { }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }

        public void Attach(string controller, int port)
        {
            if(!machine.TryGetByName(controller, out IPeripheral p) || !(p is ICAN can))
            {
                this.Log(LogLevel.Error, "no CAN controller {0}", controller);
                return;
            }
            // Attach runs again after a snapshot Load (S3-02 hibernation): the subscription came back with the
            // snapshot, the socket did not.
            can.FrameSent -= OnSent;
            this.can = can;
            client = new TcpClient("127.0.0.1", port) { NoDelay = true };
            stream = client.GetStream();
            can.FrameSent += OnSent;
            var st = stream;
            new Thread(() => Read(st)) { IsBackground = true, Name = "simora-can" }.Start();
        }

        private void Deliver(CANMessageFrame f)
        {
            can.OnFrameReceived(f);
        }

        private void OnSent(CANMessageFrame f)
        {
            var b = new byte[16];
            uint id = f.Id | (f.ExtendedFormat ? 0x80000000u : 0) | (f.RemoteFrame ? 0x40000000u : 0);
            BitConverter.GetBytes(id).CopyTo(b, 0);
            var data = f.Data ?? new byte[0];
            b[4] = (byte)Math.Min(data.Length, 8);
            Array.Copy(data, 0, b, 8, b[4]);
            var s = stream;
            if(s == null)
            {
                return;   // between Load and Attach
            }
            lock(s)
            {
                s.Write(b, 0, 16);
            }
        }

        private void Read(NetworkStream stream)
        {
            var b = new byte[16];
            try
            {
                while(true)
                {
                    int n = 0;
                    while(n < 16)
                    {
                        int k = stream.Read(b, n, 16 - n);
                        if(k <= 0)
                        {
                            return;
                        }
                        n += k;
                    }
                    uint id = BitConverter.ToUInt32(b, 0);
                    bool ext = (id & 0x80000000u) != 0, rtr = (id & 0x40000000u) != 0;
                    var data = new byte[Math.Min((int)b[4], 8)];
                    Array.Copy(b, 8, data, 0, data.Length);
                    var frame = new CANMessageFrame(id & (ext ? 0x1FFFFFFFu : 0x7FFu), data, ext, rtr);
                    // into the emulation at its next synchronisation point (not from this socket thread)
                    machine.LocalTimeSource.ExecuteInNearestSyncedState(_ => Deliver(frame));
                }
            }
            catch(Exception) { }
        }

        private readonly IMachine machine;
        private ICAN can;
        // Not part of a snapshot (Renode's Save fails on a socket): Attach connects again after Load.
        [Transient]
        private TcpClient client;
        [Transient]
        private NetworkStream stream;
    }
}
