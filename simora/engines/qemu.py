# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""QEMU engine adapter (Espressif's QEMU with Simora's patches): ESP32 firmware, device models over a socket.

Needs a QEMU built from Espressif's fork with Simora's patch (engines/qemu-patches/0001-simora.patch):
- hw/i2c/simora_i2c_bridge.c: an I2C target per chardev named simora-i2c<bus>-<addr>, same line
  protocol as the Renode bridge, real start/stop events (no read-ahead needed);
- hw/misc/simora_clock.c: "RUN <ns>" on chardev simora-clock runs the paused VM for that much virtual
  time and answers "STOPPED <now_ns>" (late by up to ~95 ms while the guest idles: see lessons);
- hw/gpio/esp32_gpio.c: GPIO0..39 registers with edge/level interrupts; chardev simora-gpio takes
  "I <pin> <level> [<ns>]" (inputs, scheduled at exact virtual times) and sends "O <pin> <level> <ns>".
- hw/ssi/esp32_spi.c: DMA and a bridge per chardev simora-spi<host>-<cs pins> (SpiBusServer protocol);
  chip-select changes come from the GPIO model in order with the bytes.
- hw/misc/simora_esp32_rmt.c: RMT transmitter; level changes go out on the GPIO channel at exact virtual times.
- hw/misc/esp32_rtc_cntl.c: light/deep sleep with timer and pin (EXT0, EXT1, GPIO) wake-up.
The flash image is merged from PlatformIO's bootloader.bin, partitions.bin and firmware.bin.
"""
import hashlib
import json
import os
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from ..bridge import wire_edges
from ..services import GUEST_IP
from .lines import LineTimes
from .renode import EngineError, by_bus, find, hand_wired, spi_lines

FWD = Path(__file__).resolve().parents[1] / "fwd.py"

def esp32_mac_crc(mac: bytes) -> int:
    """The CRC8 ESP-IDF checks the factory MAC against (ROM esp_crc8: Dallas/Maxim, reflected 0x8C, init 0)."""
    crc = 0
    for b in mac:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8C if crc & 1 else crc >> 1
    return crc


def esp32_efuse_image(mac: bytes, calibrated: bool = True) -> bytes:
    """An ESP32 eFuse file for QEMU (BLK0 7 words, BLK1-3 8 words each) with the factory MAC and its CRC, as
    every chip leaves the factory (ESP-IDF's esp_efuse_table.csv: MAC bits 32-79 of BLK0, mac[0] highest,
    CRC bits 80-87) and the ADC's reference voltage, which the ADC model's curve is made for (patch 0013). QEMU's eFuse is otherwise empty and every simulated ESP32 has MAC 00:00:00:00:00:00."""
    words = [0] * 31
    words[1] = mac[2] << 24 | mac[3] << 16 | mac[4] << 8 | mac[5]
    words[2] = mac[0] << 8 | mac[1] | esp32_mac_crc(mac) << 16
    words[4] = 0x10 << 8 if calibrated else 0   # ADC_VREF, bits 8-12, sign and magnitude in steps of 7 mV: -0, so 1100 mV; an empty field would mean "not calibrated"
    return struct.pack("<31I", *words)


S3_ADC_NOMINAL_MV = (950, 1250, 1750, 3100)   # what the top code stands for at 0, 2.5, 6 and 12 dB before ESP-IDF's correction


def esp32s3_efuse_image(mac: bytes, calibrated: bool = True) -> bytes:
    """An ESP32-S3 eFuse file for QEMU (BLK0 and BLK1 6 words, BLK2 to BLK10 8 words each): the factory MAC (BLK1, mac[5] lowest) and the ADC's
    calibration, which the ADC model's codes are made for (patch 0036). The fields are those of ESP-IDF's esp32s3/esp_efuse_table.csv; what they hold
    follows from esp_efuse_rtc_calib_get_cal_voltage(): the codes at 850 mV, each as its distance to the one of the next attenuation. The start-up
    codes (INIT_CODE) stay 0, their smallest value: the model has no offset to take away."""
    blk1, blk2 = int.from_bytes(mac, "big"), 0
    if calibrated:
        c0, c1, c2, c3 = ((4095 * 850 + mv // 2) // mv for mv in S3_ADC_NOMINAL_MV)
        blk2 |= 1 << 128   # BLK_VERSION_MAJOR: "ADC calib V1"
        unit1 = ((201, c0 - c1 - 800), (209, c1 - c2 - 700), (217, c2 - c3 - 800), (225, c3 - 900))
        unit2 = ((233, 40, 8), (241, 10, 7), (248, 20, 7))   # the same codes as unit 1: the distances that ESP-IDF takes for none
        for at, value, width in [(*f, 8) for f in unit1] + list(unit2):
            assert 0 <= value < 1 << width
            blk2 |= value << at
        blk1 |= 15 << 186   # ADC2_CAL_VOL_ATTEN3
    return bytes(24) + blk1.to_bytes(24, "little") + blk2.to_bytes(32, "little") + bytes(8 * 32)


def board_mac(board: dict) -> bytes:
    """The board's MAC: `mac` when given, else Espressif's OUI 24:0a:c4 and three bytes from the board name, so
    each board keeps one address from run to run."""
    if board.get("mac"):
        return bytes(int(x, 16) for x in board["mac"].split(":"))
    h = hashlib.sha256(board.get("name", "esp32").encode()).digest()
    return b"\x24\x0a\xc4" + h[:3]


# -icount shift: 2**5 ns per instruction (~31 M instructions per virtual second). Deterministic and about
# as fast as host-paced time for this kind of firmware (S1-02: shift 3 took 15 s, 5 ~4 s, 7 2 s, off 3.6 s
# for the BME280 scenario). Larger shifts make compute-heavy code take more virtual time: shift 5 is ~8x
# slower than a 240 MHz ESP32 (an ESP32 light-sleep entry and exit take 8 ms longer; shift 3: 1 ms, 3x host
# time). The patch kicks between the two cores every 100 us under icount (S2-01c), so a core spinning for
# the other no longer freezes it for a whole slice.
DEFAULT_ICOUNT = 5

ESP32_OFFSETS = (("bootloader.bin", 0x1000), ("partitions.bin", 0x8000), ("firmware.bin", 0x10000))
# ESP32-S3 (and the newer chips) put the second-stage bootloader at the start of the flash
CHIP_OFFSETS = {"esp32": ESP32_OFFSETS,
                "esp32s3": (("bootloader.bin", 0x0), ("partitions.bin", 0x8000), ("firmware.bin", 0x10000)),
                "esp32c3": (("bootloader.bin", 0x0), ("partitions.bin", 0x8000), ("firmware.bin", 0x10000)),
                "esp32c5": (("bootloader.bin", 0x2000), ("partitions.bin", 0x8000), ("firmware.bin", 0x10000)),   # esp-emu
                "esp32c6": (("bootloader.bin", 0x0), ("partitions.bin", 0x8000), ("firmware.bin", 0x10000))}   # esp-emu
FLASH_SIZE = {"esp32": "4MB", "esp32s3": "8MB", "esp32c3": "4MB", "esp32c5": "4MB", "esp32c6": "8MB"}   # as PlatformIO's board files say: esp-emu saves that much
HEADER_MB = {0: 1, 1: 2, 2: 4, 3: 8, 4: 16}   # byte 3 of an image, high nibble (ESP-IDF, "App Image Format"); QEMU has no larger chip


def idf_files(build_dir: Path) -> dict:
    """What `idf.py build` left for flashing, from its flasher_args.json: {"bootloader": path, "parts": [(offset, path), ...]}; {} for a folder that has
    PlatformIO's names (its ESP-IDF builds have the same file, with files of its own beside it)."""
    args = build_dir / "flasher_args.json"
    if (build_dir / "bootloader.bin").exists() or not args.exists():
        return {}
    a = json.loads(args.read_text())
    parts = [(offset, build_dir / f) for offset, f in a.get("flash_files", {}).items()]
    return {"bootloader": build_dir / a["bootloader"]["file"], "parts": parts} if parts and "bootloader" in a else {}


def flash_size(build_dir: Path, chip: str) -> str:
    """The flash the firmware was built for, at least the usual board's. ESP-IDF refuses to start on a smaller one."""
    mb = int(FLASH_SIZE[chip][:-2])
    with open(idf_files(build_dir).get("bootloader", build_dir / "bootloader.bin"), "rb") as f:
        head = f.read(4)
    if len(head) == 4 and head[0] == 0xE9:
        if head[3] >> 4 not in HEADER_MB:
            raise EngineError("the firmware is built for more than 16 MB of flash: Simora's boards have at most that")
        mb = max(mb, HEADER_MB[head[3] >> 4])
    return f"{mb}MB"


def default_exe() -> str:
    return find("QEMU_XTENSA")


def riscv_exe() -> str:
    return find("QEMU_RISCV32")


def app_offset(table: bytes) -> int:
    """Where the app goes, from a partition table: the factory partition, else the first OTA slot (as PlatformIO flashes it)."""
    rows = [struct.unpack_from("<HBBII", table, i) for i in range(0, len(table) - 31, 32)]
    apps = sorted((sub, offset) for magic, kind, sub, offset, _ in rows if magic == 0x50AA and kind == 0)
    return apps[0][1] if apps else 0x10000


def flash_image(build_dir: Path, out: Path, chip: str = "esp32") -> Path:
    """The whole flash as one file, from the parts of a build."""
    if chip not in CHIP_OFFSETS:
        raise EngineError(f"machine {chip}: Simora runs esp32, esp32s3 and esp32c3 on QEMU, esp32c5 and esp32c6 on esp-emu")
    parts, idf = [], idf_files(build_dir)
    for offset, f in idf.get("parts", []):
        if not f.exists():
            raise EngineError(f"{f} missing: build the project first (idf.py build)")
        parts.append((int(offset, 0), f))
    for name, offset in CHIP_OFFSETS[chip] if not idf else ():
        f = build_dir / name
        if not f.exists():
            raise EngineError(f"{f} missing: build the {chip} environment first")
        if name == "firmware.bin":
            offset = app_offset((build_dir / "partitions.bin").read_bytes())
        parts.append((offset, f))
    size, image, end = int(flash_size(build_dir, chip)[:-2]) << 20, out / "flash.bin", 0   # what `esptool merge_bin --fill-flash-size` writes
    with open(image, "wb") as flash:
        for offset, f in sorted(parts):
            if offset < end or offset + f.stat().st_size > size:
                raise EngineError(f"{f.name} at {offset:#x} does not fit: it overlaps another part, or the flash of {size >> 20} MB ends before it")
            flash.write(b"\xff" * (offset - end) + f.read_bytes())
            end = flash.tell()
        flash.write(b"\xff" * (size - end))
    return image


class Qemu:
    name = "qemu"

    def __init__(self, exe: str, board: dict, firmware: Path, parts: dict, uart_path: Path, out: Path,
                 forwards=(), watch=(), gpio=False, spi=None, hostfwd=(), udp=None, ble=None, serials=None, can=None, kept=None, timer_start_ms=0, functions=None):
        self.exe = exe
        image = kept or flash_image(firmware.parent, out, board.get("machine", "esp32"))
        self._image = image
        ls = socket.socket()
        ls.bind(("127.0.0.1", 0))
        ls.listen(1)
        ls.settimeout(30)
        gl = None
        if gpio:   # pin levels in, output changes out (Simora patch, hw/gpio/esp32_gpio.c)
            gl = socket.socket()
            gl.bind(("127.0.0.1", 0))
            gl.listen(1)
            gl.settimeout(30)
        self._mon_dir = tempfile.mkdtemp(prefix="tz")   # unix socket paths are limited to ~107 bytes
        typed = Path(self._mon_dir) / "console"          # what a person types: QEMU reads it as UART0's input
        os.mkfifo(typed)
        self._typed = os.open(typed, os.O_RDWR | os.O_NONBLOCK)   # open for both, so that it never ends
        self._lines = LineTimes(out / "lines.txt")
        usb = board.get("uart") == "usb"   # the console is the USB serial unit of the C3 and S3 (esp32c3_jtag.c, patch 0044)
        args = [exe, "-nographic", "-machine", board.get("machine", "esp32"), "-S",
                "-drive", f"file={image},if=mtd,format=raw", "-chardev", f"file,id={'simora-usb' if usb else 'simora-console'},path={str(uart_path).replace(',', ',,')},input-path={typed}",
                "-serial", f"file:{str(out / 'uart0.log').replace(',', ',,')}" if usb else "chardev:simora-console",
                "-chardev", f"file,id=simora-lines,path={str(out / 'lines.txt').replace(',', ',,')}",
                "-monitor", "none",
                "-chardev", f"socket,id=simora-clock,host=127.0.0.1,port={ls.getsockname()[1]},nodelay=on"]
        # UART n is QEMU's (n+1)th -serial; UART0 stays the console. UART1: the BLE controller (services/ble.py)
        # or a serial link (services/serial.py); a gap below a used UART gets "-serial null".
        links = dict(serials or {})
        if ble:
            if 1 in links:
                raise EngineError("UART1 carries the BLE controller: put the other service on UART2")
            links[1] = ble
        for n in range(1, max(links, default=0) + 1):
            args += (["-chardev", f"socket,id=tzuart{n},host=127.0.0.1,port={links[n].port},nodelay=on",
                      "-serial", f"chardev:tzuart{n}"] if n in links else ["-serial", "null"])
        if board.get("psram_mb"):   # Espressif's SSI PSRAM on SPI1 CS1 (hw/misc/ssi_psram.c)
            if board.get("machine", "esp32") == "esp32c3":
                raise EngineError("psram_mb: the ESP32-C3 has no PSRAM interface")
            args += ["-m", f"{int(board['psram_mb'])}M"]
            if board.get("psram_octal"):
                if board.get("machine") != "esp32s3":
                    raise EngineError("psram_octal: octal PSRAM is an ESP32-S3 option")
                args += ["-global", "ssi_psram.is_octal=true"]
        if (machine := board.get("machine", "esp32")) in ("esp32", "esp32s3"):   # what the factory burns: the MAC, the ADC's calibration
            efuse = out / "efuse.bin"
            image = esp32_efuse_image if machine == "esp32" else esp32s3_efuse_image
            kept or efuse.write_bytes(image(board_mac(board), board.get("adc_calibrated", True)))
            args += ["-drive", f"file={efuse},if=none,format=raw,id=efuse",
                     "-global", f"driver=nvram.{machine}.efuse,property=drive,value=efuse"]
        if board.get("network", "none") == "user":   # Ethernet behind QEMU's NAT; host = 10.0.2.2
            nic = "user,id=tznet,model=open_eth"
            for guest_port, host_port in forwards:   # scenario services at fixed guest addresses
                nic += f",guestfwd=tcp:{GUEST_IP}:{guest_port}-cmd:{sys.executable} {FWD} 127.0.0.1 {host_port}"
            for host_port, guest_port in hostfwd:   # servers on the device, reached from the host
                nic += f",hostfwd=tcp:127.0.0.1:{host_port}-:{guest_port}"
            args += ["-nic", nic]
            if udp:   # UDP services: the guest's frames pass through the runner (services/udp.py)
                args += udp.qemu_args("tznet")
        else:
            args += ["-nic", "none"]
        if gl:
            args += ["-chardev", f"socket,id=simora-gpio,host=127.0.0.1,port={gl.getsockname()[1]},nodelay=on"]
        icount = board.get("icount", DEFAULT_ICOUNT)
        # sleep=off: idle time is skipped, runs are exact and fast (S1-02). With a network the guest waits on
        # the host (NAT, a forwarding helper starting): skipping idle time then lets the guest's own timeouts
        # expire before the host answered (an HTTP request lost now and then), so idle time follows host time.
        sleep = "on" if board.get("network") == "user" else "off"
        self.networked = sleep == "on"
        if icount != "off":
            args += ["-icount", f"shift={icount},sleep={sleep}"]
        self.icount = icount
        from ..pins import parse
        for i, srv in enumerate(s for s in (spi or {}).values() if s.wires):   # driven by hand: the GPIO model counts the clock (patch 0033)
            srv.wiring = " ".join([*(str(parse(srv.wires[k], "qemu")) if k in srv.wires else "-1" for k in ("sck", "mosi", "miso")),
                                   *(f"{parse(cs, 'qemu')}:{wire_edges(p.model)}" for cs, p in srv.by_cs.items()),
                                   *(f"{parse(dc, 'qemu')}:--" for dc in srv.by_dc)])
            args += ["-chardev", f"socket,id=simora-wires{i},host=127.0.0.1,port={srv.port},nodelay=on"]
        for bus, srv in [(b, s) for b, s in (spi or {}).items() if not s.wires]:   # SPI host spi2/spi3; chip selects follow the GPIO model
            pins = "-".join(str(parse(cs, "qemu")) for cs in list(srv.by_cs) + list(srv.by_dc))   # D/C pins too
            args += ["-chardev", f"socket,id=simora-{bus}-{pins},host=127.0.0.1,port={srv.port},nodelay=on"]
        for i, w in enumerate(hand_wired(parts)):   # I2C that the firmware drives by hand (patch 0035)
            w.wiring = f"{parse(w.pins['sda'], 'qemu')} {parse(w.pins['scl'], 'qemu')}"
            args += ["-chardev", f"socket,id=simora-i2cw{i},host=127.0.0.1,port={w.port},nodelay=on"]
        seen = set()
        for p in board.get("parts", []):
            if not p["bus"].startswith("i2c") or p["bus"] == "i2c" or (p["bus"], p["address"]) in seen:   # parts behind a TCA9548A
                continue                                                           # share their address's bridge
            seen.add((p["bus"], p["address"]))
            bus = p["bus"].replace("i2c", "")
            srv = parts[p["name"]]
            args += ["-chardev", f"socket,id=simora-i2c{bus}-{p['address']:02x},host=127.0.0.1,"
                                 f"port={srv.port},nodelay=on"]
        self.monitor_path = Path(self._mon_dir) / "mon.sock"
        args[args.index("-monitor") + 1] = f"unix:{self.monitor_path},server=on,wait=off"
        self.gdb_port = int(os.environ.get("SIMORA_GDB") or 0)   # simora run --gdb PORT (plan S3-08e)
        if self.gdb_port:
            args += ["-gdb", f"tcp:127.0.0.1:{self.gdb_port}"]
        if functions:   # a block is logged when it is first translated, on its way to run; only in the functions asked for (simora/coverage.py)
            args += ["-d", "in_asm", "-dfilter", ",".join(f"{lo:#x}..{hi - 1:#x}" for lo, hi in functions.spans)]
        args += os.environ.get("SIMORA_QEMU_ARGS", "").split()   # debugging, e.g. "-d unimp"
        args += ["-trace", "m25p80_flash_erase"]   # each sector erase in qemu.log, counted by simora/flashwear.py
        self.log = open(out / "qemu.log", "w")
        self._ran, self._ran_to = set(), 0   # code_run(): addresses, and how far the log is read
        env = dict(os.environ, SIMORA_CAN_PORT=str(can.port)) if can else None   # TWAI to services/can.py
        if board.get("pwm_summary"):   # LEDC reports duty and period instead of every edge (live sessions)
            env = dict(env or os.environ, SIMORA_PWM_SUMMARY="1")
        if board.get("lenient"):   # I2C and SPI do not ask whether their signals reach pins (patch 0012)
            env = dict(env or os.environ, SIMORA_LENIENT_SETUP="1")
        if board.get("ram") != "zero":   # a chip's RAM after power-up means nothing (patch 0016)
            env = dict(env or os.environ, SIMORA_RAM_SEED="2" if kept else "1")
        if timer_start_ms:   # esp_timer after weeks of running (patch 0015)
            env = dict(env or os.environ, SIMORA_TIMER_START_US=str(timer_start_ms * 1000))
        self.proc = subprocess.Popen(args, stdout=self.log, stderr=subprocess.STDOUT, env=env)
        try:
            self.sock, _ = ls.accept()
        except socket.timeout:
            raise EngineError("QEMU did not connect its run control (is it built with simora_clock.c?)")
        finally:
            ls.close()
        if udp and board.get("network") == "user":
            try:
                udp.accept()
            except socket.timeout:
                raise EngineError("QEMU did not connect the UDP frame path (filter-redirector)")
        self.sock.settimeout(None if self.gdb_port else 60)   # a debugger may hold the CPU as long as it likes
        self.f = self.sock.makefile("rw")
        self._events, self._dac, self._ack, self._refused = [], [], threading.Event(), False
        self._pwm, self._waves, self._violations = [], [], []
        self._elock = threading.Lock()
        self._glock, self._gtail = threading.Lock(), b""
        if gl:
            try:
                self.gsock, _ = gl.accept()
            except socket.timeout:
                raise EngineError("QEMU did not connect its GPIO channel (is it built with the GPIO patch?)")
            finally:
                gl.close()
            threading.Thread(target=self._gpio_reader, daemon=True).start()
            for unit, link in links.items():
                de, baud = getattr(link, "de", None), getattr(link, "baud", None)   # an RS-485 transceiver, the rate of the other side; esp32_uart.c (patch 0043)
                if de or baud:
                    from ..pins import parse
                    self._ack.clear()
                    self.gsock.sendall(f"X {unit} {parse(de, 'qemu') if de else -1} {baud or 0}\n".encode())
                    if not self._ack.wait(10) or self._refused:
                        raise EngineError(f"services: no transceiver or baud rate on UART{unit} (QEMU without the Simora patch 0043?)")
        else:
            self.gsock = None
        r = subprocess.run([exe, "--version"], capture_output=True, text=True)
        self.version = (r.stdout.splitlines() or ["qemu"])[0] + (f", icount shift {icount} sleep {sleep}" if icount != "off" else "")
        self.now = 0.0
        self.analog_events = []   # (pin, volts, at_s) put on ADC inputs (simora/probe.py)
        self.clock = 0.0   # QEMU's own virtual time at the last stop (timed inputs must land after it)
        self.max_overshoot_s = 0.0

    def type(self, data: bytes):
        """To the console UART, as from a serial monitor."""
        os.write(self._typed, data)

    def setup_faults(self) -> list:
        """What the last bus transfers found on no pin (patch 0012): [("i2c0", "SCL"), ...], one per bus."""
        try:
            text = Path(self.log.name).read_text(errors="replace")
        except (AttributeError, OSError):
            return []
        return list(dict(re.findall(r"^simora: chip setup: (\w+) lacks ([\w ]+)", text, re.M)).items())

    def i2c_nobody(self) -> dict:
        """The I2C addresses that the firmware asked and no part of the board has (patch 0034): {"i2c0": [0x76]}."""
        try:
            text = Path(self.log.name).read_text(errors="replace")
        except (AttributeError, OSError):
            return {}
        return by_bus(re.findall(r"^simora: (i2c\d): nobody at I2C address (0x[0-9A-F]{2})", text, re.M))

    def spi_nobody(self) -> dict:
        """{bus: (bytes that no part of the board got, {pin: (bytes while it was low, times it fell for them)})} (patch 0037)."""
        try:
            text = Path(self.log.name).read_text(errors="replace")
        except (AttributeError, OSError):
            return {}
        return spi_lines(text)

    def _wait_for_gdb(self):
        """Before the first slice: wait until a debugger is connected to the GDB port (the firmware has not
        run an instruction yet, so a breakpoint on app_main or Reset_Handler still hits)."""
        from .gdbwait import wait_for_client
        wait_for_client(self.gdb_port, lambda: self.proc.poll() is not None)
        self.gdb_port_waited = True

    def run_for(self, seconds: float):
        if self.gdb_port and not getattr(self, "gdb_port_waited", False):
            self._wait_for_gdb()
        # Outputs are tagged with the requested slice end: QEMU stops ~1 ms after it, by an amount that
        # varies between runs while the firmware's behaviour does not. The largest deviation is reported.
        # RUN is relative to where QEMU stopped, so each slice asks for the time up to the slice end on the
        # session's timeline: the overshoots no longer add up (they did: 0.30 s ahead after 20 s, found by
        # the fan tachometer's timed pulses landing in QEMU's past).
        target = self.now + seconds
        ns = int(round((target - self.clock) * 1e9))
        if ns > 0:
            self.f.write(f"RUN {ns}\n")
            self.f.flush()
            try:
                answer = self.f.readline().strip()
            except socket.timeout:
                raise EngineError("QEMU did not stop after RUN")
            if not answer:
                code = self.proc.wait(timeout=5) if self.proc else None
                raise EngineError(f"QEMU closed its run control (exit code {code}); see qemu.log")
            if not answer.startswith("STOPPED "):
                raise EngineError(f"unexpected answer from QEMU run control: {answer!r}")
            self.clock = int(answer.split()[1]) / 1e9   # where QEMU's virtual clock really stopped
        if self.gsock:
            self._read_channel()
        self.max_overshoot_s = max(self.max_overshoot_s, self.clock - target)
        self.now = target

    def power_time(self) -> dict | None:
        """Seconds since this engine started in which the chip idled, slept, and had its network on (simora_clock.c, POWER)."""
        self.f.write("POWER\n")
        self.f.flush()
        name, *ns = self.f.readline().split() or [""]
        if name != "POWER" or ns[0] == "-1":   # a QEMU without patch 0028, or icount off: nobody counts instructions
            return None
        run, light, deep, radio = (int(x) / 1e9 for x in ns)
        return {"idle": max(0.0, self.clock - run - light - deep), "light": light, "deep": deep, **({"radio": radio} if self.networked else {})}

    def supply(self, name: str, volts: float):
        """VDD for the chip's brown-out detector (simora_clock.c, SUPPLY); `name` as of a pin, for what is put back after a power cut."""
        self.f.write(f"SUPPLY {round(volts * 1000)}\n")
        self.f.flush()
        answer = self.f.readline().strip()
        if not answer.startswith("SUPPLY "):
            raise EngineError(f"QEMU did not take the supply voltage ({answer!r}): it has no patch 0040")

    def usb(self, name: str, state: str):
        """The cable of the USB serial unit (patch 0044); `name` as of a pin, for what is put back after a power cut."""
        self.f.write(f"USB {('unplugged', 'closed', 'plugged').index(state)}\n")
        self.f.flush()
        answer = self.f.readline().strip()
        if not answer.startswith("USB "):
            raise EngineError(f"QEMU did not take the USB cable ({answer!r}): it has no patch 0044")

    def code_run(self) -> set:
        """The addresses of `functions` that ran since this engine started, and others beside them."""
        self.log.flush()
        with open(self.log.name, "rb") as f:   # only what is new: a live session asks every second
            f.seek(self._ran_to)
            new = f.read()
        new = new[:new.rfind(b"\n") + 1]
        self._ran_to += len(new)
        self._ran |= {int(a, 16) for a in re.findall(rb"^(0x[0-9a-f]+):", new, re.M)}
        return self._ran

    def _gpio_reader(self):
        """Answers to commands come while QEMU stands; what comes during a slice, run_for reads itself."""
        while self.gsock.fileno() >= 0:
            try:
                select.select([self.gsock], [], [])
                if not self._read_channel():
                    return
            except (OSError, ValueError):   # closed
                return

    def _read_channel(self) -> bool:
        """Everything that QEMU has sent over the GPIO channel; False when it closed it. Called by the thread, and after every slice: the thread
        alone could still be behind when a step is judged (one run in 20 on a busy machine, 2027-01-01)."""
        with self._glock:
            while select.select([self.gsock], [], [], 0)[0]:
                try:
                    data = self.gsock.recv(65536)
                except OSError:
                    data = b""
                if not data:
                    return False
                *lines, self._gtail = (self._gtail + data).split(b"\n")
                self._take(lines)
        return True

    def _take(self, lines: list):
        for line in lines:
            parts = line.decode(errors="replace").split()
            if parts in (["A"], ["E"]):
                self._refused = parts == ["E"]
                self._ack.set()
            elif len(parts) == 4 and parts[0] == "O":
                with self._elock:
                    self._events.append((f"GPIO{parts[1]}", int(parts[2]), int(parts[3]) / 1e9))
            elif len(parts) == 5 and parts[0] == "P":   # PWM summary (pwm_summary): pin, duty ppm, period ns, ns
                with self._elock:
                    self._pwm.append((f"GPIO{parts[1]}", int(parts[2]) / 1e4, 1e9 / max(1, int(parts[3])),
                                      int(parts[4]) / 1e9))
            elif len(parts) == 4 and parts[0] == "D":   # DAC output: pin, mV, virtual ns
                with self._elock:
                    self._dac.append((f"GPIO{parts[1]}", int(parts[2]), int(parts[3]) / 1e9))
            elif len(parts) == 3 and parts[0] == "v":   # a 1-Wire slot of 15..60 us: pin, virtual ns
                with self._elock:
                    self._violations.append((f"GPIO{parts[1]}", int(parts[2]) / 1e9))
            elif len(parts) == 3 and parts[0] == "w":   # a pin sensor's frame went out: pin, virtual ns
                with self._elock:
                    self._waves.append((f"GPIO{parts[1]}", int(parts[2]) / 1e9))

    schedules_inputs = True   # drive(..., at=t) lands at exactly t in virtual time, sent any time before

    def line_id(self, name: str) -> str:
        """A pin as a bridge answer names it (patch 0008): the GPIO number."""
        from ..pins import parse
        return str(parse(name, "qemu"))

    def drive_burst(self, name: str, steps: list):
        """Levels at offsets (seconds from now, level), as timed inputs in QEMU's virtual time."""
        base = getattr(self, "clock", 0.0) + 0.002
        for dt, level in steps:
            self.drive(name, level, at=base + dt)

    def drive(self, name: str, level: int, at: float | None = None):
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        when = f" {int(round(at * 1e9))}" if at is not None else ""
        self.gsock.sendall(f"I {parse(name, 'qemu')} {1 if level else 0}{when}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the level of {name}")
        if self._refused:
            raise EngineError(f"QEMU refused the level of {name} (more than 256 timed inputs in the scenario?)")

    def arm_onewire(self, name: str, o: dict):
        """Arms or updates a DS18B20 on a 1-Wire pin (hw/gpio/esp32_gpio.c, ow_edge): its ROM, what the next
        conversion measures, TH, TL and configuration at power-up, strict timing."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"O {parse(name, 'qemu')} {o['rom'].hex()} {int(o['temp16'])} {o['th']} {o['tl']} "
                           f"{o['cfg']} {1 if o['strict'] else 0}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the 1-Wire device on {name}")
        if self._refused:
            raise EngineError(f"QEMU refused the 1-Wire device on {name} (QEMU without the Simora 1-Wire patch?)")

    def read_violations(self) -> list:
        """(pin, at_s) of 1-Wire slots of 15..60 us (neither a 1 nor a 0) since the last call (strict)."""
        with self._elock:
            out, self._violations = self._violations, []
        return out

    def read_waves(self) -> list:
        """(pin, at_s) of armed frames that went out since the last call (a DHT answered a start signal)."""
        with self._elock:
            out, self._waves = self._waves, []
        return out

    def arm_echo(self, trig: str, echo: str, e: dict):
        """Arms an echo pulse: when the firmware ends a high pulse of e["min_high_ns"] on trig, echo goes high
        e["delay_ns"] later for e["width_ns"] (hw/gpio/esp32_gpio.c, echo_check)."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"E {parse(trig, 'qemu')} {parse(echo, 'qemu')} {int(e['min_high_ns'])} "
                           f"{int(e['delay_ns'])} {int(e['width_ns'])}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the echo for {trig}")
        if self._refused:
            raise EngineError(f"QEMU refused the echo for {trig} (QEMU without the Simora echo patch?)")

    def arm_hx711(self, sck: str, dout: str, h: dict):
        """Arms an HX711 on PD_SCK pin sck, or updates its codes (hw/gpio/esp32_gpio.c, hx_edge): h["period_ns"],
        h["settle_ns"] and h["codes"], the 24-bit codes for channel A gain 128, channel B gain 32, A gain 64."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"H {parse(sck, 'qemu')} {parse(dout, 'qemu')} {int(h['period_ns'])} {int(h['settle_ns'])} "
                           f"{' '.join(str(int(c)) for c in h['codes'])}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the HX711 on {sck}")
        if self._refused:
            raise EngineError(f"QEMU refused the HX711 on {sck} (QEMU without the Simora HX711 patch?)")

    def arm_amux(self, slot: int, sel: list, sig: str, volts: list):
        """Arms analog multiplexer slot 0/1 or sets its channel voltages; esp32_gpio.c, amux_update (patch 0009)."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        mv = " ".join(str(int(round(v * 1000))) for v in volts)
        self._ack.clear()
        self.gsock.sendall(f"U {int(slot)} {parse(sig, 'qemu')} {len(sel)} "
                           f"{' '.join(str(parse(p, 'qemu')) for p in sel)} {mv}\n".encode())
        if not self._ack.wait(10):
            raise EngineError("QEMU did not take the analog multiplexer")
        if self._refused:
            raise EngineError("QEMU refused the analog multiplexer (QEMU without the Simora patch 0009?)")

    def arm_keypad(self, slot: int, rows: list, cols: list, pressed: int):
        """Arms key matrix slot 0/1 or sets its held keys (bit r * len(cols) + c); esp32_gpio.c, kp_update."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        pins = " ".join(str(parse(p, "qemu")) for p in list(rows) + list(cols))
        self._ack.clear()
        self.gsock.sendall(f"M {int(slot)} {len(rows)} {len(cols)} {pins} {int(pressed):x}\n".encode())
        if not self._ack.wait(10):
            raise EngineError("QEMU did not take the keypad")
        if self._refused:
            raise EngineError("QEMU refused the keypad (QEMU without the Simora patch 0006?)")

    def arm_shift165(self, sh_ld: str, clk: str, qh: str, data: int):
        """Arms a 74HC165 or sets its parallel inputs (data bit 7 = H .. bit 0 = A); esp32_gpio.c, sr165."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"L {parse(sh_ld, 'qemu')} {parse(clk, 'qemu')} {parse(qh, 'qemu')} {int(data) & 0xFF}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the 74HC165 on {sh_ld}")
        if self._refused:
            raise EngineError(f"QEMU refused the 74HC165 on {sh_ld} (QEMU without the Simora patch 0005?)")

    def arm_tm1637(self, clk: str, dio: str):
        """Answers a TM1637's ACK: DIO low from the 8th to the 9th falling clock of every byte (esp32_gpio.c, tm_ack)."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"K {parse(clk, 'qemu')} {parse(dio, 'qemu')}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the TM1637 on {clk}")
        if self._refused:
            raise EngineError(f"QEMU refused the TM1637 on {clk} (QEMU without the Simora patch 0004?)")

    def arm_wave(self, name: str, f: dict):
        """Arms the pulse-width frame a single-wire sensor sends when the firmware releases the pin after
        holding it low for f["min_low_ns"] (hw/gpio/esp32_gpio.c, wave_check)."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        bits = f["bits"]
        hexs = f"{bits:0{(f['nbits'] + 3) // 4}x}"
        t = " ".join(str(int(f[k])) for k in ("wait_ns", "resp_low_ns", "resp_high_ns", "bit_low_ns", "high0_ns",
                                               "high1_ns", "end_low_ns"))
        self._ack.clear()
        self.gsock.sendall(f"W {parse(name, 'qemu')} {int(f['min_low_ns'])} {t} {f['nbits']} {hexs}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the frame for {name}")
        if self._refused:
            raise EngineError(f"QEMU refused the frame for {name} (QEMU without the Simora wave patch?)")

    def analog(self, name: str, volts: float):
        """Puts a voltage on an ADC pin of the ESP32-S3 (the SENS model turns it into a code, hw/misc/simora_esp32s3_sens.c)."""
        from ..pins import parse
        self._put(name, f"V {parse(name, 'qemu')} {int(round(volts * 1000))}")
        self.analog_events.append((name, float(volts), round(self.now, 9)))   # the voltmeter's ADC record

    def follow(self, name: str, signal, since: float):
        """The pin follows a signal that began at `since` (this engine's time, may be before its start)."""
        from ..pins import parse
        path = Path(self._mon_dir) / f"{name}.signal"
        signal.save(path, round(since * 1e9), parse(name, "qemu"))
        self._put(name, f"Y {parse(name, 'qemu')} {path}")
        self.analog_events.append((name, signal.mean(), round(self.now, 9)))

    def _put(self, name: str, line: str):
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"{line}\n".encode())
        if not self._ack.wait(10):
            raise EngineError(f"QEMU did not take the voltage of {name}")
        if self._refused:
            raise EngineError(f"QEMU refused the voltage of {name}")

    def read_pwm(self) -> list:
        """(pin, duty %, Hz, at_s) of PWM outputs that changed, when the board sets pwm_summary."""
        with self._elock:
            out, self._pwm = self._pwm, []
        return out

    def read_dac(self) -> list:
        with self._elock:
            out, self._dac = self._dac, []
        return out

    def line_times(self) -> list:
        return self._lines.take()

    def read_gpio(self) -> list:
        with self._elock:
            out, self._events = self._events, []
        return out

    def _monitor(self, command: str) -> bytes:
        """One command to QEMU's monitor, between two slices; its answer."""
        with socket.socket(socket.AF_UNIX) as m:
            m.settimeout(10)
            m.connect(str(self.monitor_path))
            buf = b""
            m.sendall(command.encode() + b"\n")
            while buf.count(b"(qemu)") < 2:   # banner prompt, then the prompt after the command
                data = m.recv(4096)
                if not data:
                    break
                buf += data
        return buf

    def set_link(self, up: bool):
        """Takes the emulated Ethernet link down or up (QEMU monitor set_link)."""
        buf = self._monitor(f"set_link open_eth.0 {'on' if up else 'off'}")
        if b"not found" in buf or b"Error" in buf:
            raise EngineError("set_link failed: " + buf.decode(errors="replace")[-200:])

    def memory(self, at: int, n: int) -> bytes:
        """RAM as it is now (simora/stacks.py)."""
        path = Path(self._mon_dir) / "ram"
        self._monitor(f'pmemsave {at:#x} {n} "{path}"')
        return path.read_bytes()

    def registers(self, at: int, words: int) -> list:
        """Peripheral registers as a debugger reads them (simora/pinscan.py)."""
        text = self._monitor(f"xp /{words}wx {at:#x}").decode(errors="replace")
        return [int(v, 16) for v in re.findall(r"0x([0-9a-f]{8})\b", text)[-words:]]   # the command is echoed first

    def hold_bus(self, bus: str, line: int, pulses: int = 9, within: tuple = ()):
        """A part keeps SDA (1, for `pulses` clocks) or SCL (2) of an I2C unit low, or lets go (0); esp32_i2c.c, esp32_i2c_hold (patches 0041, 0042).
        within: (address, bytes, us): it holds SCL only after so many bytes of a transfer, for so long (0: until it lets go)."""
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"Z {bus[-1]} {line} {pulses}{' %d %d %d' % (*within[:2], within[2] * 1000) if within else ''}\n".encode())
        if not self._ack.wait(10) or self._refused:
            raise EngineError(f"fault: no pins are set up as SDA and SCL of {bus} yet (or QEMU without the Simora patch 0042)")

    def hold_wires(self, pins: dict, line: int, pulses: int = 9):
        """A part on an I2C bus by hand keeps SDA (1, until SCL was clocked `pulses` times) or SCL (2) low, or lets go (0); esp32_gpio.c, i2cw_hold (patch 0039)."""
        from ..pins import parse
        if not self.gsock:
            raise EngineError("no GPIO channel: the runner opens it when a scenario uses pins")
        self._ack.clear()
        self.gsock.sendall(f"B {parse(pins['sda'], 'qemu')} {line} {pulses}\n".encode())
        if not self._ack.wait(10) or self._refused:
            raise EngineError("QEMU did not take the held I2C line (QEMU without the Simora patch 0039?)")

    def flash_read(self, offset: int, size: int) -> bytes:
        """What the flash holds there now: QEMU writes its flash file while it runs."""
        with open(self._image, "rb") as f:
            f.seek(offset)
            return f.read(size)

    def flash_bytes(self, out: Path) -> dict:
        """The flash as it is now, {address: bytes}, for simora/flashfill.py."""
        return {0: self._image.read_bytes()}

    def cut_power(self, path: Path) -> Path:
        """The process ended; the flash is in its file, which a new engine takes as `kept`. RAM and every register are gone."""
        self.close()
        return self._image

    def close(self):
        try:
            if self.gsock:
                try:
                    self.gsock.shutdown(socket.SHUT_RDWR)   # the reader leaves its select
                except OSError:
                    pass
                self.gsock.close()
            self.sock.close()
        finally:
            self.proc.kill()
            self.proc.wait(timeout=10)
            self.log.close()
            if self._typed is not None:
                os.close(self._typed)
                self._typed = None
            shutil.rmtree(self._mon_dir, ignore_errors=True)
