# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""An input that follows a signal instead of one value: a formula or a recording (plan phase 25/03).

In a scenario, wherever a model's input takes a number:
    x_mg: {sine: {amp: 1000, hz: 500}, offset: 0, noise: 20, seed: 1}        sine: also a list of tones; phase_deg
    x_mg: {file: run.csv, rate_hz: 26667, column: 2, scale: 1000}            csv, or raw little-endian int16 (.i16) and float32 (.f32)
The signal begins when it is set. Between two samples of a file the last one holds, after its end too (`repeat: true` begins again).
Noise is Gaussian with `noise` as its RMS value; the same seed, input and time give the same value in every run.
"""
import array
import csv
import math
import random
import sys
from pathlib import Path

FORMATS = {".csv": "csv", ".txt": "csv", ".i16": "int16", ".f32": "float32"}
FILES_KEPT = 16
_files = {}   # (path, its time, format, column, columns) -> samples: three axes and a power cycle read it once


def _samples(path: Path, form: str, column: int, columns: int) -> array.array:
    key = (str(path), path.stat().st_mtime_ns, form, column, columns)
    if key in _files:
        return _files[key]
    if form == "csv":
        out = array.array("d")
        with open(path, newline="") as f:
            for n, row in enumerate(csv.reader(f), 1):
                if not row or row[0].lstrip().startswith("#"):
                    continue
                try:
                    v = float(row[column - 1])
                except (ValueError, IndexError):
                    if out or n > 1:       # the first line may name the columns
                        raise ValueError(f"{path.name}, line {n}: no number in column {column}") from None
                    continue
                out.append(v)
    else:
        raw = array.array("h" if form == "int16" else "f")
        data = path.read_bytes()
        if len(data) % (raw.itemsize * columns):
            raise ValueError(f"{path.name}: {len(data)} bytes are not whole rows of {columns} {form} values")
        raw.frombytes(data)
        if sys.byteorder == "big":
            raw.byteswap()
        out = raw[column - 1::columns]
    if not out:
        raise ValueError(f"{path.name}: no samples")
    if not all(map(math.isfinite, out)):
        raise ValueError(f"{path.name}: a sample is not a finite number")
    while len(_files) >= FILES_KEPT:       # a workbench that runs for weeks
        _files.pop(next(iter(_files)))
    _files[key] = out
    return out


class Signal:
    """at(seconds since it was set) -> value. ValueError for a specification that cannot work."""

    def __init__(self, spec: dict, base: Path = Path(".")):
        self.spec = spec
        self.offset, self.noise = float(spec.get("offset", 0)), float(spec.get("noise", 0))
        self.tones, self.samples = [], None
        if "file" in spec:
            path = Path(base) / spec["file"]
            if not path.is_file():
                raise ValueError(f"file {spec['file']} not found")
            if "rate_hz" not in spec:
                raise ValueError("a file needs rate_hz, its samples per second")
            form = spec.get("format") or FORMATS.get(path.suffix.lower())
            if form is None:
                raise ValueError(f"file {spec['file']}: say its format (csv, int16 or float32)")
            column, columns = spec.get("column", 1), spec.get("columns", 1)
            if form != "csv" and column > columns:
                raise ValueError(f"column {column} of {columns} (columns: how many values a row of the raw file has)")
            self.samples, self.rate = _samples(path, form, column, columns), float(spec["rate_hz"])
            self.scale, self.repeat = float(spec.get("scale", 1)), bool(spec.get("repeat"))
        elif "sine" in spec:
            tones = spec["sine"] if isinstance(spec["sine"], list) else [spec["sine"]]
            self.tones = [(float(t["amp"]), 2 * math.pi * t["hz"], math.radians(t.get("phase_deg", 0))) for t in tones]
        if self.noise:
            r = random.Random(spec.get("seed", 0))
            self._gauss = [r.gauss(0.0, self.noise) for _ in range(1 << 14)]

    def span(self) -> tuple:
        """Lowest and highest value without the noise (for tones: the bound)."""
        if self.samples:
            ends = [self.offset + self.scale * v for v in (min(self.samples), max(self.samples))]
            return min(ends), max(ends)
        a = sum(abs(t[0]) for t in self.tones)
        return self.offset - a, self.offset + a

    def mean(self) -> float:
        """What a voltmeter shows."""
        return self.offset + (self.scale * sum(self.samples) / len(self.samples) if self.samples else 0)

    def at(self, t: float, salt: int = 0) -> float:
        v = self.offset
        if self.samples:
            i = max(0, int(t * self.rate + 1e-6))
            n = len(self.samples)
            v += self.scale * self.samples[i % n if self.repeat else min(i, n - 1)]
        for amp, w, phase in self.tones:
            v += amp * math.sin(w * t + phase)
        if self.noise:                       # a value for each nanosecond: splitmix64 picks it
            z = (round(t * 1e9) + 0x9E3779B97F4A7C15 * (salt + 1)) & 0xFFFFFFFFFFFFFFFF
            z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9 & 0xFFFFFFFFFFFFFFFF
            z = (z ^ z >> 27) * 0x94D049BB133111EB & 0xFFFFFFFFFFFFFFFF
            v += self._gauss[(z ^ z >> 31) & 0x3FFF]
        return v


    def save(self, path: Path, start_ns: int, salt: int):
        """For an engine that works the values out itself (QEMU patch 0023, engines/AnalogSignal.cs): volts, doubles in the machine's order."""
        samples, noise = self.samples or [], self._gauss if self.noise else []
        head = [self.offset, start_ns, salt, self.rate if samples else 0, self.scale if samples else 0, bool(samples) and self.repeat,
                len(self.tones), len(samples), len(noise)]
        path.write_bytes(array.array("d", [*head, *(x for t in self.tones for x in t), *samples, *noise]).tobytes())


def label(spec) -> str:
    """For a step's description."""
    if not isinstance(spec, dict):
        return str(spec)
    if "file" in spec:
        return f"{spec['file']}[{spec.get('column', 1)}]"
    tones = spec.get("sine", [])
    return "+".join(f"{t['amp']:g}@{t['hz']:g}Hz" for t in (tones if isinstance(tones, list) else [tones])) or "noise"
