"""Check that a debugger and Simora's time slices do not get in each other's way on QEMU (plan S3-08e).

Drives the QEMU engine and its GDB stub directly (a minimal GDB remote protocol client), so the timing of
every case is exact instead of depending on when a person presses Ctrl-C:

1. before GDB's first continue the firmware does not run, even when Simora asks for a slice;
2. a slice end is not reported to GDB (it used to arrive as SIGINT and broke `next`);
3. Ctrl-C during the pause between two slices is answered at once and GDB keeps the CPU: Simora's next
   slice waits until GDB continues;
4. Ctrl-C while the CPU runs is answered, and the slice it interrupted ends after GDB continues;
5. single steps across slice ends are all answered, and the slices still end.

    python checks/gdb_slices.py [firmware.elf]     # default: spikes/i2c-env esp32c3 build

Needs the patched qemu-system-riscv32 (QEMU_RISCV32 or engines/qemu-build.sh) and the firmware built.
"""
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from simora.engines import qemu  # noqa: E402


class Rsp:
    """Just enough of the GDB remote protocol: packets with acks, the 0x03 interrupt, stop replies."""

    def __init__(self, port):
        for _ in range(50):   # QEMU opens the GDB port a moment after its run control connects
            try:
                self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
                break
            except ConnectionRefusedError:
                time.sleep(0.1)
        else:
            raise RuntimeError(f"nothing listens on GDB port {port}")
        self.buf = b""

    def send(self, data: str):
        cs = sum(data.encode()) & 0xFF
        self.s.sendall(f"${data}#{cs:02x}".encode())

    def interrupt(self):
        self.s.sendall(b"\x03")

    def packet(self, timeout):
        """The next packet's payload, or None if none arrives in `timeout` seconds."""
        end = time.monotonic() + timeout
        while True:
            self.buf = self.buf.lstrip(b"+")
            start = self.buf.find(b"$")
            hash_ = self.buf.find(b"#", start)
            if start >= 0 and hash_ >= 0 and len(self.buf) >= hash_ + 3:
                data = self.buf[start + 1:hash_].decode()
                self.buf = self.buf[hash_ + 3:]
                self.s.sendall(b"+")
                return data
            left = end - time.monotonic()
            if left <= 0:
                return None
            self.s.settimeout(left)
            try:
                chunk = self.s.recv(4096)
            except socket.timeout:
                return None
            if not chunk:
                raise RuntimeError("GDB stub closed the connection")
            self.buf += chunk

    def ask(self, data, timeout=5):
        self.send(data)
        return self.packet(timeout)


class Slice(threading.Thread):
    """One run_for in the background, so the check can watch whether it returns."""

    def __init__(self, engine, seconds):
        super().__init__(daemon=True)
        self.engine, self.seconds, self.error = engine, seconds, None
        self.start()

    def run(self):
        try:
            self.engine.run_for(self.seconds)
        except Exception as e:   # reported by expect()
            self.error = e


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


FAILS = []


def expect(ok, what):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        FAILS.append(what)


def main():
    elf = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "spikes/i2c-env/.pio/build/esp32c3/firmware.elf"
    if not elf.exists():
        sys.exit(f"{elf}: build it first (pio run -e esp32c3)")
    port = free_port()
    os.environ["SIMORA_GDB"] = str(port)
    out = Path(tempfile.mkdtemp(prefix="simora-gdb-"))
    engine = qemu.Qemu(qemu.riscv_exe(), {"machine": "esp32c3"}, elf, {}, out / "uart.log", out)
    try:
        # the engine waits for a client in its first run_for; connect first
        rsp = Rsp(port)
        stop = rsp.ask("?")
        expect(stop is not None and stop[0] in "ST", f"GDB attached, stop reply {stop!r}")

        # 1. held before the first continue
        sl = Slice(engine, 0.01)
        sl.join(1.0)
        expect(sl.is_alive(), "a slice does not start the firmware before GDB's first continue")
        rsp.send("c")
        sl.join(10)
        expect(not sl.is_alive() and sl.error is None, f"the slice ends after GDB continues ({sl.error})")

        # 2. slice ends are not reported to GDB
        for _ in range(20):
            engine.run_for(0.005)
        expect(rsp.packet(0.5) is None, "20 slice ends sent nothing to GDB")

        # 3. Ctrl-C in the pause between two slices
        rsp.interrupt()
        reply = rsp.packet(2)
        expect(reply is not None and reply.startswith("T02"), f"Ctrl-C between slices answered ({reply!r})")
        pc_before = rsp.ask("p20")   # RISC-V pc is register 32
        sl = Slice(engine, 0.01)
        sl.join(1.0)
        expect(sl.is_alive(), "the next slice waits while GDB holds the CPU")
        expect(rsp.ask("p20") == pc_before, "the CPU stood still while held")
        rsp.send("c")
        sl.join(10)
        expect(not sl.is_alive() and sl.error is None, "the slice ends after GDB continues")
        expect(rsp.packet(0.3) is None, "and nothing was reported for it")

        # 4. Ctrl-C while the CPU runs a long slice
        t0, w0 = engine.clock, time.monotonic()
        sl = Slice(engine, 200.0)   # an idle firmware warps through virtual time: make the slice long
        time.sleep(0.05)
        running = sl.is_alive()
        rsp.interrupt()
        expect(running, "the slice was still running when Ctrl-C was sent")
        reply = rsp.packet(2)
        expect(reply is not None and reply.startswith("T02"), f"Ctrl-C during a slice answered ({reply!r})")
        time.sleep(0.5)
        expect(sl.is_alive(), "the interrupted slice does not end early")
        rsp.send("c")
        sl.join(120)
        expect(not sl.is_alive() and sl.error is None and engine.clock - t0 >= 200.0,
               f"it ends at its own end after continue ({engine.clock - t0:.3f} s virtual, "
               f"{time.monotonic() - w0:.1f} s wall)")

        # 5. single steps across slice ends: 1 us slices, about 30 instructions each at icount 5
        rsp.interrupt()
        reply = rsp.packet(2)
        expect(reply is not None and reply.startswith("T02"), "Ctrl-C before stepping")
        answered, slices = 0, 0
        sl = Slice(engine, 1e-6)
        for _ in range(300):
            reply = rsp.ask("s", timeout=2)
            if reply and reply.startswith("T05"):
                answered += 1
            if not sl.is_alive():
                slices += 1
                sl = Slice(engine, 1e-6)
        expect(answered == 300, f"300 single steps answered ({answered})")
        expect(slices >= 3, f"slices kept ending while stepping ({slices})")
        rsp.send("c")
        sl.join(10)
        expect(not sl.is_alive(), "the last slice ends after continue")
    finally:
        engine.close()
    print("FAIL: " + "; ".join(FAILS) if FAILS else "all passed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
