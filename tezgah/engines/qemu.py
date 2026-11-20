"""QEMU engine adapter (Espressif's QEMU with Tezgah's patches): ESP32 firmware, device models over a socket.

Needs a QEMU built from Espressif's fork with two Tezgah additions (patches in engines/qemu-patches/):
- hw/i2c/tezgah_i2c_bridge.c: an I2C target per chardev named tezgah-i2c<bus>-<addr>, same line
  protocol as the Renode bridge, real start/stop events (no read-ahead needed);
- hw/misc/tezgah_clock.c: "RUN <ns>" on chardev tezgah-clock runs the paused VM for exactly that much
  virtual time and answers "STOPPED <now_ns>".
The flash image is merged from PlatformIO's bootloader.bin, partitions.bin and firmware.bin.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from ..services import GUEST_IP
from .renode import EngineError

FWD = Path(__file__).resolve().parents[1] / "fwd.py"

# -icount shift: 2**5 ns per instruction (~31 M instructions per virtual second). Deterministic and about
# as fast as host-paced time for this kind of firmware (S1-02: shift 3 took 15 s, 5 ~4 s, 7 2 s, off 3.6 s
# for the BME280 scenario). Larger shifts make compute-heavy code take more virtual time.
DEFAULT_ICOUNT = 5

ESP32_OFFSETS = (("bootloader.bin", 0x1000), ("partitions.bin", 0x8000), ("firmware.bin", 0x10000))


def default_exe() -> str:
    exe = os.environ.get("QEMU_XTENSA")
    if not exe:
        raise EngineError("set QEMU_XTENSA to qemu-system-xtensa built with Tezgah's patches")
    return exe


def esptool() -> list:
    explicit = os.environ.get("TEZGAH_ESPTOOL")
    if explicit:
        return ["python3", explicit]
    pio = Path.home() / ".platformio" / "packages"
    for d in sorted(pio.glob("tool-esptoolpy*")):
        if (d / "esptool.py").exists():
            return ["python3", str(d / "esptool.py")]
    raise EngineError("esptool not found: set TEZGAH_ESPTOOL or install PlatformIO's tool-esptoolpy")


def flash_image(build_dir: Path, out: Path) -> Path:
    parts = []
    for name, offset in ESP32_OFFSETS:
        f = build_dir / name
        if not f.exists():
            raise EngineError(f"{f} missing: build the ESP32 environment first")
        parts += [hex(offset), str(f)]
    image = out / "flash.bin"
    r = subprocess.run(esptool() + ["--chip", "esp32", "merge_bin", "--fill-flash-size", "4MB",
                                    "-o", str(image)] + parts, capture_output=True, text=True)
    if r.returncode:
        raise EngineError("esptool merge_bin failed: " + (r.stderr or r.stdout).strip()[-300:])
    return image


class Qemu:
    name = "qemu"

    def __init__(self, exe: str, board: dict, firmware: Path, parts: dict, uart_path: Path, out: Path,
                 forwards=()):
        self.exe = exe
        image = flash_image(firmware.parent, out)
        ls = socket.socket()
        ls.bind(("127.0.0.1", 0))
        ls.listen(1)
        ls.settimeout(30)
        args = [exe, "-nographic", "-machine", board.get("machine", "esp32"), "-S",
                "-drive", f"file={image},if=mtd,format=raw", "-serial", f"file:{uart_path}",
                "-monitor", "none",
                "-chardev", f"socket,id=tezgah-clock,host=127.0.0.1,port={ls.getsockname()[1]},nodelay=on"]
        if board.get("network", "none") == "user":   # Ethernet behind QEMU's NAT; host = 10.0.2.2
            nic = "user,model=open_eth"
            for guest_port, host_port in forwards:   # scenario services at fixed guest addresses
                nic += f",guestfwd=tcp:{GUEST_IP}:{guest_port}-cmd:{sys.executable} {FWD} 127.0.0.1 {host_port}"
            args += ["-nic", nic]
        else:
            args += ["-nic", "none"]
        icount = board.get("icount", DEFAULT_ICOUNT)
        if icount != "off":   # time from instruction counts: the same bus traffic every run (S1-02)
            args += ["-icount", f"shift={icount},sleep=off"]
        self.icount = icount
        for p in board.get("parts", []):
            bus = p["bus"].replace("i2c", "")
            srv = parts[p["name"]]
            args += ["-chardev", f"socket,id=tezgah-i2c{bus}-{p['address']:02x},host=127.0.0.1,"
                                 f"port={srv.port},nodelay=on"]
        self._mon_dir = tempfile.mkdtemp(prefix="tz")   # unix socket paths are limited to ~107 bytes
        self.monitor_path = Path(self._mon_dir) / "mon.sock"
        args[args.index("-monitor") + 1] = f"unix:{self.monitor_path},server=on,wait=off"
        self.log = open(out / "qemu.log", "w")
        self.proc = subprocess.Popen(args, stdout=self.log, stderr=subprocess.STDOUT)
        try:
            self.sock, _ = ls.accept()
        except socket.timeout:
            raise EngineError("QEMU did not connect its run control (is it built with tezgah_clock.c?)")
        finally:
            ls.close()
        self.sock.settimeout(60)
        self.f = self.sock.makefile("rw")
        r = subprocess.run([exe, "--version"], capture_output=True, text=True)
        self.version = (r.stdout.splitlines() or ["qemu"])[0] + (f", icount shift {icount}" if icount != "off" else "")
        self.now = 0.0
        self.max_overshoot_s = 0.0

    def run_for(self, seconds: float):
        # Outputs are tagged with the requested slice end: QEMU stops ~1 ms after it, by an amount that
        # varies between runs while the firmware's behaviour does not. The largest deviation is reported.
        self.f.write(f"RUN {int(round(seconds * 1e9))}\n")
        self.f.flush()
        try:
            answer = self.f.readline().strip()
        except socket.timeout:
            raise EngineError("QEMU did not stop after RUN")
        if not answer.startswith("STOPPED "):
            raise EngineError(f"unexpected answer from QEMU run control: {answer!r}")
        target = self.now + seconds
        self.max_overshoot_s = max(self.max_overshoot_s, int(answer.split()[1]) / 1e9 - target)
        self.now = target

    def set_link(self, up: bool):
        """Takes the emulated Ethernet link down or up (QEMU monitor set_link), between two slices."""
        with socket.socket(socket.AF_UNIX) as m:
            m.settimeout(10)
            m.connect(str(self.monitor_path))
            buf = b""
            m.sendall(f"set_link open_eth.0 {'on' if up else 'off'}\n".encode())
            while buf.count(b"(qemu)") < 2:   # banner prompt, then the prompt after the command
                data = m.recv(4096)
                if not data:
                    break
                buf += data
        if b"not found" in buf or b"Error" in buf:
            raise EngineError("set_link failed: " + buf.decode(errors="replace")[-200:])

    def close(self):
        try:
            self.sock.close()
        finally:
            self.proc.kill()
            self.proc.wait(timeout=10)
            self.log.close()
            shutil.rmtree(self._mon_dir, ignore_errors=True)
