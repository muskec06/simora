// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora: a computer at the other end of a chip's USB cable, for the device units of the STM32 (Stm32Otg.cs, Stm32UsbFs.cs).
// It does what Linux does with a serial port: 100 ms after the pull-up of D+ it resets the bus, reads the descriptors, gives an address, chooses configuration 1,
// sets 115200 8N1 and, when a terminal opens the port, DTR and RTS. Only then it asks the bulk endpoint for data. To the rest of Simora it is a UART: what the
// firmware sends are its characters, and characters written to it go to the firmware.
//   Cable 2: a terminal has the port open (from the start); 1: a computer, but no terminal; 0: no computer         Pins "DM:...;DP:..." (the format of ChipSetup.cs)
// A packet takes its time at 12 Mbit/s; a transfer that the firmware is not ready for is asked again 50 us later or when the firmware gets ready.
// Without 48 MHz (0.25 %) or the pins the computer sees no device, and the log says which.
// Its text goes into the file of each unit (model_file in renode.py); classes of other files are asked by name, as Renode's compiler cache wants it.
namespace Antmicro.Renode.Peripherals.UART
{
    using System;
    using System.Collections.Generic;
    using System.Linq;
    using Antmicro.Migrant;
    using Antmicro.Renode.Core;
    using Antmicro.Renode.Logging;
    using Antmicro.Renode.Peripherals.Bus;
    using Antmicro.Renode.Peripherals.Timers;
    using Antmicro.Renode.Time;

    public abstract class SimoraUsbComputer : IUART
    {
        protected SimoraUsbComputer(IMachine machine)
        {
            this.machine = machine;
            turn = Clock("simora-usb-host", Turn);
            frame = Clock("simora-usb-frame", Frame);
        }

        public uint BaudRate { get { return 115200; } }
        public Bits StopBits { get { return Bits.One; } }
        public Parity ParityBit { get { return Parity.None; } }

        [field: Transient]
        public event Action<byte> CharReceived;

        public void Pins(string needs)
        {
            pins = needs;
        }

        public void Cable(int state)
        {
            if(cable == state)
            {
                return;
            }
            var was = cable;
            cable = state;
            if(state == 0)
            {
                stage = Stage.Away;
                control = null;
                suspended = true;
                BusSilent();             // no frames: 3 ms later the bus counts as suspended
            }
            else if(was == 0)
            {
                Look();
            }
            else
            {
                Kick();
            }
        }

        public void WriteChar(byte value)
        {
            typed.Enqueue(value);
            Kick();
        }

        public abstract void Reset();

        // What a unit tells and does.
        protected abstract bool Attached { get; }                       // on, and D+ pulled up
        protected abstract bool WantsFrames { get; }
        protected abstract void StartOfFrame();
        protected abstract void BusSilent();
        protected abstract void BusReset();
        protected abstract void BusReady();
        protected abstract bool Setup(byte[] request);
        protected abstract bool Stalled(bool asksIn);                   // endpoint 0
        protected abstract byte[] TakeIn(int endpoint);                 // what the computer's token finds: the packet, or null for a NAK
        protected abstract bool GiveOut(int endpoint, byte[] data);     // false: a NAK

        protected void Forget()                                         // the chip restarts
        {
            foreach(var timer in new[] { turn, frame })
            {
                timer.Reset();
                timer.EventEnabled = true;
            }
            stage = Stage.Away;
            suspended = true;
            control = null;
            answer = new byte[0];
            port = null;
            open = false;
            typed.Clear();
        }

        protected uint FrameNumber()
        {
            return suspended ? 0 : (uint)(machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds) & 0x3FFF;
        }

        protected void Frames()
        {
            if(!frame.Enabled && stage > Stage.Seen && WantsFrames)
            {
                Run(frame, 1000 - machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds % 1000);
            }
        }

        private void Frame()
        {
            frame.Enabled = false;
            if(stage > Stage.Seen && WantsFrames)
            {
                StartOfFrame();
                Run(frame, 1000);
            }
        }

        protected void Look()                                           // after whatever may change Attached
        {
            if(!Attached)
            {
                stage = Stage.Away;
                control = null;
                return;
            }
            if(stage != Stage.Away || cable == 0)
            {
                return;
            }
            stage = Stage.Seen;
            Run(turn, 100000);                                          // a computer lets the plug settle (USB 2.0, 7.1.7.3)
        }

        private void Turn()
        {
            turn.Enabled = false;
            switch(stage)
            {
            case Stage.Away:
                return;
            case Stage.Seen:
                if(Lacking())
                {
                    return;
                }
                stage = Stage.Reset;
                suspended = false;
                this.Log(LogLevel.Info, "Simora: USB: the computer resets the bus");
                BusReset();
                Run(turn, 10000);
                return;
            case Stage.Reset:
                stage = Stage.Setup;
                BusReady();
                Frames();
                first = 8;
                step = 0;
                port = null;
                open = false;
                Run(turn, 10000);
                return;
            }
            if(control == null)
            {
                Next();
            }
            if(control != null)
            {
                Talk();
                return;
            }
            if(stage == Stage.Ready && open)
            {
                Serial();
            }
        }

        private object Told(string unit, string method, params object[] values)
        {
            IPeripheral p;
            return machine.TryGetByName("sysbus." + unit, out p) ? p.GetType().GetMethod(method).Invoke(p, values) : null;
        }

        private bool Lacking()
        {
            var clock = (double)(Told("clockTree", "get_Usb") ?? -1.0);
            var missing = pins == "" ? "" : (string)(Told("chipSetup", "Missing", pins) ?? "");
            if(missing != "")
            {
                this.Log(LogLevel.Warning, "chip setup: {0} lacks {1}", machine.GetLocalName(this), missing);
                return true;
            }
            if(clock >= 0 && Math.Abs(clock - 48e6) > 48e6 * 0.0025)
            {
                this.Log(LogLevel.Warning, "chip setup: {0} lacks a clock of 48 MHz not {1:0} kHz", machine.GetLocalName(this), clock / 1e3);
                return true;
            }
            return false;
        }

        private void Next()                                             // the next request of the computer, if there is one
        {
            if(stage == Stage.Setup)
            {
                switch(step++)
                {
                case 0: Ask(0x80, 6, 0x0100, 0, 64); return;
                case 1: Ask(0x00, 5, 7, 0, 0); return;
                case 2: Ask(0x80, 6, 0x0100, 0, 18); return;
                case 3: Ask(0x80, 6, 0x0200, 0, 9); return;
                case 4: Ask(0x80, 6, 0x0200, 0, answer.Length > 3 ? answer[2] | answer[3] << 8 : 9); return;
                case 5: port = Find(answer); Ask(0x00, 9, answer.Length > 5 ? answer[5] : 1, 0, 0); return;
                case 6:
                    if(port == null)
                    {
                        this.Log(LogLevel.Warning, "Simora: USB: the computer found no serial port (CDC) in this device");
                        stage = Stage.Other;
                        return;
                    }
                    Ask(0x21, 0x20, 0, port[0], 7, new byte[] { 0x00, 0xC2, 0x01, 0x00, 0, 0, 8 });
                    return;
                default:
                    stage = Stage.Ready;
                    break;
                }
            }
            if(stage == Stage.Ready && open != (cable == 2))
            {
                open = cable == 2;
                Ask(0x21, 0x22, open ? 3 : 0, port[0], 0);
            }
        }

        // {interface of the control requests, bulk IN endpoint, bulk OUT endpoint, its packet size} of the first serial port in the descriptors.
        private static int[] Find(byte[] d)
        {
            int comm = -1, here = -1, kind = -1, into = -1, from = -1, size = 64;
            for(var i = 0; i + 1 < d.Length && d[i] > 1; i += d[i])
            {
                if(d[i + 1] == 4 && i + 5 < d.Length)
                {
                    here = d[i + 2];
                    kind = d[i + 5];
                    comm = kind == 2 && comm < 0 ? here : comm;
                }
                else if(d[i + 1] == 5 && kind == 10 && i + 5 < d.Length && (d[i + 3] & 3) == 2)
                {
                    if((d[i + 2] & 0x80) != 0) { into = into < 0 ? d[i + 2] & 0xF : into; } else if(from < 0) { from = d[i + 2]; size = d[i + 4] | d[i + 5] << 8; }
                }
            }
            return comm >= 0 && into > 0 && from > 0 && size > 0 ? new[] { comm, into, from, size } : null;
        }

        private void Ask(int type, int request, int value, int index, int length, byte[] data = null)
        {
            control = new byte[] { (byte)type, (byte)request, (byte)value, (byte)(value >> 8), (byte)index, 0, (byte)length, (byte)(length >> 8) };
            give = data;
            answer = (type & 0x80) != 0 ? new byte[0] : answer;
            phase = 0;
            tries = 0;
        }

        private void Talk()
        {
            if(phase == 0)
            {
                if(Setup(control)) { phase = 1; }
                else if(++tries > 20000) { Give("does not answer"); return; }
                Run(turn, 60);
                return;
            }
            var reads = (control[0] & 0x80) != 0;
            var asksIn = phase == 1 ? reads || give == null : !reads;  // the direction of this token: a STALL counts only there (ST's library stalls IN after the data)
            if(Stalled(asksIn)) { Give("refuses (STALL)"); return; }
            if(++tries > 20000) { Give("does not answer"); return; }
            var done = false;
            if(phase == 1 && reads)
            {
                var part = TakeIn(0);
                if(part != null)
                {
                    answer = answer.Concat(part).ToArray();
                    if(answer.Length > 7 && control[3] == 1) { first = answer[7]; }        // bMaxPacketSize0 of the device descriptor
                    phase = part.Length < first || answer.Length >= (control[6] | control[7] << 8) ? 2 : 1;
                }
            }
            else if(phase == 1 && give != null)
            {
                phase = GiveOut(0, give) ? 2 : 1;
            }
            else
            {
                done = reads ? GiveOut(0, new byte[0]) : TakeIn(0) != null;
            }
            if(done)
            {
                tries = 0;
                control = null;
            }
            Run(turn, 50);
        }

        private void Give(string why)                                   // up with this request
        {
            this.Log(LogLevel.Warning, "Simora: USB: the device {0} the request {1}", why, BitConverter.ToString(control).Replace("-", " "));
            if(tries > 20000 || stage == Stage.Setup && step < 7)
            {
                stage = Stage.Other;
            }
            control = null;
            Run(turn, 50);
        }

        private void Serial()
        {
            var us = 0.0;
            var part = TakeIn(port[1]);
            if(part != null)
            {
                us += 10 + part.Length * 0.67;
                foreach(var b in part) { CharReceived?.Invoke(b); }
            }
            if(typed.Count > 0)
            {
                var some = typed.Take(Math.Min(typed.Count, port[3])).ToArray();
                if(GiveOut(port[2], some))
                {
                    us += 10 + some.Length * 0.67;
                    for(var i = 0; i < some.Length; i++) { typed.Dequeue(); }
                }
            }
            if(us > 0)
            {
                Run(turn, us);
            }
        }

        protected void Kick()                                           // the firmware did something that a waiting transfer may need
        {
            if(stage >= Stage.Ready && !turn.Enabled)
            {
                Run(turn, 50);
            }
        }

        private void Run(LimitTimer timer, double us)
        {
            timer.Enabled = false;
            timer.Limit = Math.Max(1, (ulong)Math.Round(us * 48));
            timer.ResetValue();
            timer.Enabled = true;
        }

        private LimitTimer Clock(string name, Action done)
        {
            var timer = new LimitTimer(machine.ClockSource, 48000000, this, name, 1, Direction.Descending, false, WorkMode.OneShot, true, false, 1);
            timer.LimitReached += done;
            return timer;
        }

        private enum Stage { Away, Other, Seen, Reset, Setup, Ready }

        protected bool suspended;
        protected readonly IMachine machine;
        private readonly LimitTimer turn, frame;
        private readonly Queue<byte> typed = new Queue<byte>();
        private Stage stage;
        private int cable = 2, step, phase, tries, first;
        private int[] port;
        private bool open;
        private byte[] control, give, answer;
        private string pins = "";
    }
}
