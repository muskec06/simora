# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Reads LabWired's declarative I2C device files (MIT, github.com/w1ne/labwired-core, configs/devices/*.yaml)
as Simora device models: `model: labwired.bme280` loads <devices dir>/bme280.yaml.

This is an interpreter written from their published format and documentation, not a copy of their code;
the device files are theirs (MIT, (c) 2026 Andrii Shylenko) and stay in their checkout (LABWIRED_DEVICES,
or ../ext/labwired/labwired-core/configs/devices next to the Simora checkout's parent).

Supported (register mode of `primitive: i2c_device`):
  registers: name, addr, width, endian, access (r | rw), reset, write_mask, signed, source, encode
    {scale, offset, clamp_min, clamp_max, round}, scale_from {register, mask, shift, map}
  i2c: default_address, auto_increment, unmapped_byte
  derived producers (the exact integer pipelines of parts like the BME280): `quantize` (float expression),
    `integer` and `invert` (bindings, `of`, `when`, binary search with the predecessor tie rule), over an
    integer expression language (+ - * / with truncation, shl, shr, min, max, abs, comparisons in guards).
  metadata.inputs: input names, ranges and defaults.
Anything else (commands, crc8, fifo, pages, calendars, ...) is refused by name, so coverage is countable:
`python -m simora.labwired --survey DIR`.
"""
import math
import os
import re
import sys
from pathlib import Path

import yaml

from .model import RegisterDevice

SUPPORTED_I2C = {"default_address", "registers", "auto_increment", "unmapped_byte"}
SUPPORTED_REG = {"name", "addr", "width", "endian", "access", "reset", "write_mask", "signed", "source",
                 "encode", "scale_from"}
SUPPORTED_ENCODE = {"scale", "offset", "clamp_min", "clamp_max", "round"}
SUPPORTED_BEHAVIOR = {"primitive", "i2c", "derived"}


class Unsupported(ValueError):
    pass


def devices_dir() -> Path:
    env = os.environ.get("LABWIRED_DEVICES")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "ext" / "labwired" / "labwired-core" / "configs" / "devices"


# --- expressions ---------------------------------------------------------------------------------------

TOKEN = re.compile(r"\s*(\d+\.?\d*(?:[eE][-+]?\d+)?|[A-Za-z_]\w*|[<>!=]=?|[-+*/(),])")


def _tokens(src: str) -> list:
    out, pos = [], 0
    src = src.strip()
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m:
            raise Unsupported(f"unexpected character in expression {src!r} at {pos}")
        out.append(m.group(1))
        pos = m.end()
    return out


class Expr:
    """Recursive-descent expression over a name -> number scope. integer=True: LabWired's checked i64
    arithmetic (division truncates toward zero, shifts 0..63); False: floats (quantize expressions)."""

    def __init__(self, src: str, integer: bool):
        self.src, self.integer, self.t, self.i = src, integer, _tokens(src), 0
        self.tree = self._sum()
        if self.i != len(self.t):
            raise Unsupported(f"trailing input in expression {src!r}")

    def _peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def _next(self):
        tok = self._peek()
        self.i += 1
        return tok

    def _sum(self):
        a = self._prod()
        while self._peek() in ("+", "-"):
            op = self._next()
            a = (op, a, self._prod())
        return a

    def _prod(self):
        a = self._atom()
        while self._peek() in ("*", "/"):
            op = self._next()
            a = (op, a, self._atom())
        return a

    def _atom(self):
        tok = self._next()
        if tok is None:
            raise Unsupported(f"expression {self.src!r} ends early")
        if tok == "-":
            return ("neg", self._atom())
        if tok == "(":
            e = self._sum()
            if self._next() != ")":
                raise Unsupported(f"missing ) in {self.src!r}")
            return e
        if tok[0].isdigit():
            return ("num", int(tok) if self.integer else float(tok))
        if self._peek() == "(":
            self._next()
            args = [self._sum()]
            while self._peek() == ",":
                self._next()
                args.append(self._sum())
            if self._next() != ")":
                raise Unsupported(f"missing ) in {self.src!r}")
            if tok not in ("shl", "shr", "min", "max", "abs"):
                raise Unsupported(f"function {tok}() in expression {self.src!r}")
            return ("call", tok, args)
        return ("var", tok)

    def __call__(self, scope: dict):
        return self._eval(self.tree, scope)

    def _eval(self, n, scope):
        k = n[0]
        if k == "num":
            return n[1]
        if k == "var":
            if n[1] not in scope:
                raise KeyError(n[1])
            v = scope[n[1]]
            return int(v) if self.integer else float(v)
        if k == "neg":
            return -self._eval(n[1], scope)
        if k == "call":
            a = [self._eval(x, scope) for x in n[2]]
            f = n[1]
            if f == "abs":
                return abs(a[0])
            if f == "min":
                return min(a)
            if f == "max":
                return max(a)
            if not 0 <= a[1] <= 63:
                raise ValueError(f"shift count {a[1]} outside [0, 63]")
            return a[0] >> a[1] if f == "shr" else a[0] << a[1]
        a, b = self._eval(n[1], scope), self._eval(n[2], scope)
        if k == "+":
            return a + b
        if k == "-":
            return a - b
        if k == "*":
            return a * b
        if self.integer:
            if b == 0:
                raise ValueError("integer division by zero")
            q = abs(a) // abs(b)           # Rust: truncate toward zero
            return q if (a >= 0) == (b >= 0) else -q
        return a / b if b else 0.0


def _guard(src: str):
    m = re.fullmatch(r"(.+?)(>=|<=|==|!=|>|<)(.+)", src.replace(" ", ""))
    if not m:
        raise Unsupported(f"guard {src!r}")
    a, op, b = Expr(m.group(1), True), m.group(2), Expr(m.group(3), True)
    f = {">": lambda x, y: x > y, ">=": lambda x, y: x >= y, "<": lambda x, y: x < y,
         "<=": lambda x, y: x <= y, "==": lambda x, y: x == y, "!=": lambda x, y: x != y}[op]
    return lambda scope: f(a(scope), b(scope))


class Program:
    """Bindings evaluated in order over the outer slots (floats, imported as integers) and local values."""

    def __init__(self, spec: dict):
        self.bindings = [(b["name"], Expr(b["expr"], True), _guard(b["when"]) if "when" in b else None)
                         for b in spec.get("bindings", [])]
        self.of = Expr(spec["of"], True)
        self.when = _guard(spec["when"]) if "when" in spec else None
        self.variable = spec.get("variable")

    def run(self, slots: dict, x=None) -> int:
        scope = {k: v for k, v in slots.items()}
        if self.variable:
            scope[self.variable] = x
        for name, expr, guard in self.bindings:
            scope[name] = 0 if guard and not guard(scope) else expr(scope)
        if self.when and not self.when(scope):
            return 0
        return self.of(scope)


def _round_half_away(v: float) -> int:
    return int(math.floor(abs(v) + 0.5)) * (1 if v >= 0 else -1)


def _inverse(prog: Program, slots: dict, bounds, target: int) -> int:
    lo, hi = bounds
    lower = lo
    while lo < hi:
        mid = lo + (hi - lo) // 2
        if prog.run(slots, mid) < target:
            lo = mid + 1
        else:
            hi = mid
    here = abs(prog.run(slots, lo) - target)
    if lo > lower and abs(prog.run(slots, lo - 1) - target) <= here:
        return lo - 1
    return lo


# --- the device ---------------------------------------------------------------------------------------

def check_supported(d: dict, path: str = ""):
    b = d.get("behavior", {})
    if b.get("primitive") != "i2c_device":
        raise Unsupported(f"{path}: primitive {b.get('primitive')!r} is not i2c_device")
    extra = set(b) - SUPPORTED_BEHAVIOR
    extra |= {f"i2c.{k}" for k in set(b.get("i2c", {})) - SUPPORTED_I2C}
    for r in b.get("i2c", {}).get("registers", []):
        extra |= {f"register.{k}" for k in set(r) - SUPPORTED_REG}
        extra |= {f"encode.{k}" for k in set(r.get("encode", {})) - SUPPORTED_ENCODE}
    if "registers" not in b.get("i2c", {}):
        extra.add("i2c without registers")
    for step in b.get("derived", []):
        if not {"quantize", "integer", "invert"} & set(step):
            extra.add("derived:" + ",".join(sorted(set(step) - {"name"})))
    if extra:
        raise Unsupported(f"{path}: not supported yet: {', '.join(sorted(extra))}")


class LabwiredI2c(RegisterDevice):
    """A RegisterDevice whose reads come from LabWired's register table and derived producers."""

    def __init__(self, doc: dict, name: str):
        check_supported(doc, name)
        b = doc["behavior"]
        i2c = b["i2c"]
        inputs = {i["key"]: {"unit": i.get("unit", ""), "range": [i.get("min", float("-inf")), i.get("max", float("inf"))],
                             "default": i.get("default", 0.0)}
                  for i in doc.get("metadata", {}).get("inputs", [])}
        spec = {"name": name, "version": "labwired", "bus": {"i2c": {
                    "addresses": [i2c.get("default_address", 0)], "auto_increment": i2c.get("auto_increment", True)}},
                "inputs": inputs, "registers": []}
        self.lw_regs = {r["name"]: r for r in i2c["registers"]}
        self.by_addr = {}
        for r in i2c["registers"]:
            for k in range(r.get("width", 1)):
                self.by_addr[r["addr"] + k] = r
        self.unmapped = i2c.get("unmapped_byte", 0)
        self.derived = []
        for step in b.get("derived", []):
            if "quantize" in step:
                q = step["quantize"]
                self.derived.append(("quantize", step["name"], Expr(q["expr"], False), q.get("rounding", "nearest")))
            elif "integer" in step:
                self.derived.append(("integer", step["name"], Program(step["integer"])))
            else:
                inv = step["invert"]
                tgt = inv["target"]
                neg = tgt.startswith("-")
                self.derived.append(("invert", step["name"], Program(inv), inv["over"], tgt.lstrip("-"), neg))
        self.slots = {}
        super().__init__(spec)

    def on_reset(self):
        self.words = {n: r.get("reset", 0) for n, r in self.lw_regs.items()}
        self.inputs = {}
        self._derive()

    def _derive(self):
        slots = {k: v.get("default", 0.0) for k, v in self.spec["inputs"].items()}
        slots.update(self.inputs)
        for step in self.derived:
            kind, name = step[0], step[1]
            if kind == "quantize":
                v = step[2](slots)
                slots[name] = float(_round_half_away(v) if step[3] == "nearest" else math.floor(v))
            elif kind == "integer":
                slots[name] = float(step[2].run(slots))
            else:
                _, _, prog, bounds, tgt, neg = step
                target = int(slots[tgt]) * (-1 if neg else 1)
                slots[name] = float(_inverse(prog, slots, bounds, target))
        self.slots = slots

    def on_input(self, name, value):
        self._derive()

    def _extra_scale(self, r) -> float:
        sf = r.get("scale_from")
        if not sf:
            return 1.0
        word = self.words[sf["register"]]
        return float(sf["map"].get((word >> sf.get("shift", 0)) & sf.get("mask", 0xFF), 1.0))

    def _word(self, r) -> int:
        w = r.get("width", 1)
        if "source" in r:
            e = r.get("encode", {})
            raw = self.slots.get(r["source"], 0.0) * e.get("scale", 1.0) * self._extra_scale(r) + e.get("offset", 0.0)
            if "clamp_min" in e:
                raw = max(raw, e["clamp_min"])
            if "clamp_max" in e:
                raw = min(raw, e["clamp_max"])
            c = _round_half_away(raw) if e.get("round", "nearest") == "nearest" else math.floor(raw)
            if r.get("signed"):
                c = max(-(1 << (8 * w - 1)), min((1 << (8 * w - 1)) - 1, c))
            else:
                c = max(0, min((1 << (8 * w)) - 1, c))
            return c & ((1 << (8 * w)) - 1)
        return self.words[r["name"]]

    def _byte(self, addr: int) -> int:
        r = self.by_addr.get(addr)
        if r is None:
            return self.unmapped
        w = r.get("width", 1)
        k = addr - r["addr"]
        shift = 8 * k if r.get("endian", "be") == "le" else 8 * (w - 1 - k)
        return (self._word(r) >> shift) & 0xFF

    def on_read(self, addr):
        return self._byte(addr)

    def i2c_read(self, count: int) -> bytes:
        out = bytearray()
        inc = getattr(self, "_i2c_inc", self.auto_increment)
        for _ in range(count):
            out.append(self._byte(self.ptr))
            if inc:
                self.ptr = (self.ptr + 1) & 0xFF
        return bytes(out)

    def i2c_write(self, data: bytes):
        if not data:
            return
        self._i2c_inc = self.auto_increment
        self.ptr = data[0]
        for v in data[1:]:
            r = self.by_addr.get(self.ptr)
            if r is not None and r.get("access", "r") == "rw":
                w = r.get("width", 1)
                k = self.ptr - r["addr"]
                shift = 8 * k if r.get("endian", "be") == "le" else 8 * (w - 1 - k)
                mask = r.get("write_mask", (1 << (8 * w)) - 1)
                word = self.words[r["name"]]
                word = (word & ~(0xFF << shift)) | ((v << shift) & mask & (0xFF << shift))
                self.words[r["name"]] = word
            if self.auto_increment:
                self.ptr = (self.ptr + 1) & 0xFF


def load(name: str, devices: Path | None = None) -> LabwiredI2c:
    """name: the file stem, e.g. 'bme280'."""
    f = (devices or devices_dir()) / f"{name}.yaml"
    if not f.exists():
        raise FileNotFoundError(f"LabWired device file {f} not found (set LABWIRED_DEVICES)")
    return LabwiredI2c(yaml.safe_load(f.read_text()), name)


def survey(directory: Path) -> dict:
    ok, refused = [], {}
    for f in sorted(directory.glob("*.yaml")):
        d = yaml.safe_load(f.read_text())
        if d.get("behavior", {}).get("primitive") != "i2c_device":
            continue
        try:
            LabwiredI2c(d, f.stem)
            ok.append(f.stem)
        except Unsupported as ex:
            refused[f.stem] = str(ex).split(": not supported yet: ")[-1]
        except Exception as ex:   # noqa: BLE001 - a survey reports, it does not stop
            refused[f.stem] = f"error: {ex}"
    return {"ok": ok, "refused": refused}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--survey":
        r = survey(Path(sys.argv[2]))
        print(f"{len(r['ok'])} of {len(r['ok']) + len(r['refused'])} i2c_device files load")
        for k, v in r["refused"].items():
            print(f"  {k}: {v}")
