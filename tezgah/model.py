"""Device models: a register file described in YAML plus behaviour hooks in Python.

A model file `models/<name>.yaml` lists the registers (address, size, reset value, access), the bus
and the inputs a scenario may set; `behaviour: <file>.py:<Class>` names a subclass of RegisterDevice
that adds what a table cannot say (calibration, conversions, commands). `load(name)` returns an
instance. Unlisted addresses read 0 and ignore writes, like reserved registers on most parts.
"""
import importlib.util
from pathlib import Path

import yaml

MODELS = Path(__file__).resolve().parents[1] / "models"


class RegisterDevice:
    def __init__(self, spec: dict):
        self.spec = spec
        self.name = spec["name"]
        self.access = {}      # byte address -> "ro" | "rw" | "wo"
        self.reg_addr = {}    # register name -> first byte address
        for r in spec.get("registers", []):
            self.reg_addr[r["name"]] = r["addr"]
            for i in range(r.get("size", 1)):
                self.access[r["addr"] + i] = r.get("access", "rw")
        bus = spec.get("bus", {}).get("i2c", {})
        self.auto_increment = bus.get("auto_increment", True)
        self.addresses = bus.get("addresses", [])
        self.inputs = {}
        self.reset()

    # --- hooks for behaviour classes ---
    def on_reset(self):
        pass

    def on_write(self, addr: int, value: int):
        """Called after a byte was written to a writable address."""

    def on_input(self, name: str, value: float):
        """Called after an input changed."""

    # --- state ---
    def reset(self):
        self.regs = bytearray(256)
        for r in self.spec.get("registers", []):
            reset = r.get("reset", 0)
            data = reset if isinstance(reset, list) else [reset]
            for i, b in enumerate(data):
                self.regs[r["addr"] + i] = b
        self.ptr = 0
        self.on_reset()

    def reg(self, name: str, size: int = 1) -> bytes:
        a = self.reg_addr[name]
        return bytes(self.regs[a:a + size])

    def set_input(self, name: str, value: float):
        spec = self.spec.get("inputs", {})
        if name not in spec:
            raise KeyError(f"{self.name} has no input {name!r}; inputs: {', '.join(spec)}")
        lo, hi = spec[name].get("range", [float("-inf"), float("inf")])
        if not lo <= value <= hi:
            raise ValueError(f"{self.name}.{name} = {value} is outside {lo}..{hi}")
        self.inputs[name] = float(value)
        self.on_input(name, float(value))

    # --- I2C register protocol: first written byte sets the pointer ---
    def i2c_write(self, data: bytes):
        if not data:
            return
        self.ptr = data[0]
        for b in data[1:]:
            a = self.ptr
            if self.access.get(a) in ("rw", "wo"):
                self.regs[a] = b
                self.on_write(a, b)
            if self.auto_increment:
                self.ptr = (self.ptr + 1) & 0xFF

    def i2c_read(self, count: int) -> bytes:
        out = bytearray()
        for _ in range(count):
            a = self.ptr
            out.append(self.regs[a] if self.access.get(a) in ("ro", "rw") else 0)
            if self.auto_increment:
                self.ptr = (self.ptr + 1) & 0xFF
        return bytes(out)


def load(name: str, models_dir: Path = MODELS) -> RegisterDevice:
    spec = yaml.safe_load((models_dir / f"{name}.yaml").read_text())
    file, _, cls = spec["behaviour"].partition(":")
    mod_spec = importlib.util.spec_from_file_location(f"tezgah_model_{name}", models_dir / file)
    mod = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(mod)
    return getattr(mod, cls)(spec)
