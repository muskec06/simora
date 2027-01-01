# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""An NMEA GPS receiver on a UART (S2-33): the runner plays the module a firmware's GPS reader talks to.

Scenario:
    services:
      gps:
        uart: 2                                   # the device's UART (ESP32 UART2 / STM32 USART2)
        fix: {lat: 41.0082, lon: 28.9784, alt: 40.0, sats: 8}     # optional, these are the defaults' shape
        every: 1                                  # seconds between fixes (virtual time), default 1
    steps:
      - gps: {lat: 39.93, lon: 32.86}             # the receiver moves
      - expect: {gps: {received: 'PMTK220'}}      # the firmware sent a line matching this

Every `every` seconds the module sends a GGA and an RMC sentence with valid checksums, so a reader sees
complete lines on its own time. Bytes the firmware sends are collected into lines and logged. Not modelled:
baud-rate timing (bytes move at once), a cold start without a fix, other sentence types, PMTK/UBX acknowledgements.
"""
from .serial import SerialLink


def checksum(body: str) -> str:
    c = 0
    for ch in body:
        c ^= ord(ch)
    return f"{c:02X}"


def sentence(body: str) -> bytes:
    return f"${body}*{checksum(body)}\r\n".encode()


def dm(value: float, width: int) -> str:
    """Degrees to the NMEA ddmm.mmmm (width 2 for latitude, 3 for longitude) text."""
    value = abs(value)
    deg = int(value)
    return f"{deg:0{width}d}{(value - deg) * 60:07.4f}"


class GpsReceiver(SerialLink):
    def __init__(self, clock, spec: dict):
        super().__init__()
        self.clock = clock
        self.uart = spec["uart"]
        self.baud = spec.get("baud")   # its own rate, for the engine; none: it takes the firmware's
        self.every = float(spec.get("every", 1))
        self.fix = {"lat": 41.0082, "lon": 28.9784, "alt": 40.0, "sats": 8, **spec.get("fix", {})}
        self.events = []            # at_s, kind ("rx" a line from the firmware / "tx" a fix sent), text
        self.rx = b""
        self.next_at = self.every

    def set(self, **kw):
        with self.lock:
            self.fix.update(kw)

    def log(self, **kw):
        self.events.append({"at_s": round(self.clock(), 3), **kw})

    def on_bytes(self, data: bytes):
        self.rx += data
        while b"\n" in self.rx:
            line, self.rx = self.rx.split(b"\n", 1)
            text = line.decode(errors="replace").strip()
            if text:
                self.log(kind="rx", text=text)

    def tick(self, now: float):
        """Called between time slices: sends the fixes that came due."""
        with self.lock:
            while now + 1e-9 >= self.next_at:
                t = int(self.next_at)
                hhmmss = f"{t // 3600 % 24:02d}{t // 60 % 60:02d}{t % 60:02d}.00"
                f = self.fix
                ns = "N" if f["lat"] >= 0 else "S"
                ew = "E" if f["lon"] >= 0 else "W"
                lat, lon = dm(f["lat"], 2), dm(f["lon"], 3)
                gga = f"GPGGA,{hhmmss},{lat},{ns},{lon},{ew},1,{int(f['sats']):02d},0.9,{f['alt']:.1f},M,0.0,M,,"
                rmc = f"GPRMC,{hhmmss},A,{lat},{ns},{lon},{ew},0.0,0.0,271126,,,A"
                self.send(sentence(gga) + sentence(rmc))
                self.log(kind="tx", text="$" + gga)
                self.next_at += self.every
