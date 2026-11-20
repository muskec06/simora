"""Renode engine adapter: starts Renode with its monitor on a TCP port and drives it command by command.

Lessons (docs/lessons.md): the monitor speaks telnet. It opens with DO BINARY, WILL ECHO, WILL SGA,
WONT LINEMODE and, if the client does not answer, waits about 13 s before it serves the first prompt;
answering at once cuts start-up from ~16 s to ~3.5 s. A command sent before the first prompt loses its
start, so the client waits for a prompt after every command. Errors come back as text, so every answer
is checked for them.
"""
import os
import re
import socket
import subprocess
import time
from pathlib import Path

ANSI = re.compile(rb"\x1b\[[0-9;]*m|\xff[\xfb-\xfe].|\xff\xfa.*?\xff\xf0", re.S)
PROMPT = re.compile(r"\((?:monitor|[\w.-]+)\) $")
ERRORS = ("There was an error", "No such command", "Could not", "Exception")
SOCKET_I2C = Path(__file__).resolve().parent / "SocketI2C.cs"


class EngineError(RuntimeError):
    pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Renode:
    name = "renode"

    def __init__(self, exe: str, board: dict, firmware: Path, parts: dict, uart_path: Path, out: Path,
                 forwards=()):   # no network on Renode boards yet
        self._start(exe, out / "renode.log")
        try:
            self.version = self.cmd("version").splitlines()[0]
        except (EngineError, IndexError):
            self.version = "renode"
        self.cmd(f"include @{SOCKET_I2C}")
        self.cmd('mach create "tezgah"')
        self.cmd(f"machine LoadPlatformDescription @{board['platform']}")
        for p in board.get("parts", []):
            self.cmd(f'machine LoadPlatformDescriptionFromString "{p["name"]}: I2C.TezgahSocketI2C @ {p["bus"]} '
                     f'{p["address"]:#x} {{ port: {parts[p["name"]].port}; readAhead: 32 }}"')
        self.cmd(f"sysbus LoadELF @{firmware}")
        self.cmd(f"sysbus.{board['uart']} CreateFileBackend @{uart_path} true")
        self.now = 0.0

    def _start(self, exe: str, log_path: Path):
        self.exe = exe
        self.port = free_port()
        self.log = open(log_path, "w")
        self.proc = subprocess.Popen([exe, "--disable-gui", "-P", str(self.port)],
                                     stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.time() + 60
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", self.port), timeout=1)
                break
            except OSError:
                if time.time() > deadline or self.proc.poll() is not None:
                    raise EngineError(f"Renode did not open its monitor port ({exe})")
                time.sleep(0.2)
        self.sock.settimeout(0.2)
        self._buf = b""
        self._negotiate()
        for _ in range(15):   # an empty line wakes the monitor; one sent during telnet negotiation is lost
            try:
                self.cmd("", timeout=2)
                break
            except EngineError:
                if self.proc.poll() is not None:
                    raise
        else:
            raise EngineError("Renode's monitor never showed a prompt")

    def _negotiate(self):
        """Answers the monitor's telnet options: WILL BINARY, DO ECHO, DO SGA, DONT LINEMODE."""
        deadline = time.time() + 5
        while b"\xff\xfc\x22" not in self._buf and time.time() < deadline:
            try:
                self._buf += self.sock.recv(64)
            except socket.timeout:
                pass
        self.sock.sendall(b"\xff\xfb\x00\xff\xfd\x01\xff\xfd\x03\xff\xfe\x22")

    def cmd(self, line: str, timeout: float = 60.0) -> str:
        self.sock.sendall((line + "\n").encode())
        deadline = time.time() + timeout
        while True:
            text = ANSI.sub(b"", self._buf).decode(errors="replace").replace("\r", "")
            m = PROMPT.search(text)
            if m:
                self._buf = b""
                out = text[: m.start()]
                if line and out.startswith(line):
                    out = out[len(line):]
                out = out.strip()
                if any(e in out for e in ERRORS):
                    raise EngineError(f"{line!r}: {out}")
                return out
            if time.time() > deadline:
                raise EngineError(f"no prompt after {line!r} within {timeout} s")
            try:
                data = self.sock.recv(65536)
                if not data:
                    raise EngineError("Renode closed the monitor connection")
                self._buf += data
            except socket.timeout:
                if self.proc.poll() is not None:
                    raise EngineError("Renode exited")

    def run_for(self, seconds: float):
        self.cmd(f'emulation RunFor "{seconds:.6f}"', timeout=120)
        self.now += seconds

    def close(self):
        try:
            self.sock.sendall(b"quit\n")
        except OSError:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()


def default_exe() -> str:
    exe = os.environ.get("RENODE")
    if not exe:
        raise EngineError("set RENODE to the renode executable (Renode 1.15.3 portable)")
    return exe
