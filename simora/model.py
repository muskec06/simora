# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Device models: a register file described in YAML plus behaviour hooks in Python.

A model file `models/<name>.yaml` lists the registers (address, size, reset value, access), the bus
and the inputs a scenario may set; `behaviour: <file>.py:<Class>` names a subclass of RegisterDevice
that adds what a table cannot say (calibration, conversions, commands). `load(name)` returns an
instance. Unlisted addresses read 0 and ignore writes, like reserved registers on most parts.
"""
import difflib
import importlib.util
import re
from pathlib import Path

import yaml

from . import data
from .signals import Signal

MODELS = data("models")


def input_value(spec: dict, name: str, value):
    """The value of a model's input as the model takes it, or ValueError: a number in its range, or for `type: uid`
    a card's UID in hex ("" for none), given as text: YAML reads 04112233 as a number. `type: point` is a touch, "x,y"
    in percent of the screen ("" for none), `type: text` any text up to `max` bytes."""
    if spec.get("type") == "text":
        text = value if isinstance(value, str) else f"{value:g}" if isinstance(value, (int, float)) else None
        if text is None or len(text.encode()) > spec["max"]:
            raise ValueError(f"{name}: text of at most {spec['max']} bytes")
        return text
    if spec.get("type") == "point":
        try:
            at = [float(v) for v in value.split(",")] if value.strip() else []
        except (AttributeError, ValueError):
            at = [-1.0]
        if len(at) not in (0, 2) or not all(0 <= v <= 100 for v in at):
            raise ValueError(f'{name}: {value!r} is not a point: "x,y" in percent of the screen from its top left corner, '
                             'e.g. "25,50", or "" for no touch')
        return ",".join(f"{v:.6g}" for v in at)
    if spec.get("type") == "uid":
        sizes = spec["bytes"]
        text = "".join(c for c in value if c not in " :-").upper() if isinstance(value, str) else None
        if text is None or not set(text) <= set("0123456789ABCDEF") or len(text) not in [0, *(2 * n for n in sizes)]:
            raise ValueError(f"{name}: {value!r} is not a UID: text (in quotes) with {' or '.join(str(2 * n) for n in sizes)} "
                             'hex digits, or "" for no card')
        if len(text) == 8 and text.startswith("88"):
            raise ValueError(f"{name}: a 4-byte UID does not begin with 88 (it announces a longer one)")
        return text
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name}: {value!r} is not a number") from None
    lo, hi = spec.get("range", [float("-inf"), float("inf")])
    if not lo <= v <= hi:
        raise ValueError(f"{name} = {value} is outside {lo}..{hi}")
    return v


class RegisterDevice:
    DEFAULTS: dict = {}   # input name -> the value read until it is set (the workbench sliders start there)
    SPI_ANSWERS_WITHIN = False   # an answer hangs on earlier bits of the byte it is given in (an ADC that is told its channel): bridge.py `ahead`
    SPI_MODES: tuple = (0, 3)   # clock modes (CPOL << 1 | CPHA) the part takes; most sample on the rising edge, either way the clock idles
    SECOND: tuple = ()    # further I2C addresses the part answers on by itself (simora/secondaddr.py): `second_write`, `second_read`, `second_nack`
    KEEPS: tuple = ()     # attributes that survive a loss of power: EEPROM and flash cells, what a battery backs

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
        self.i2c_increment_bit = bus.get("increment_bit")   # register address bit that asks for auto-increment
        self.addresses = bus.get("addresses", [])
        spi = spec.get("bus", {}).get("spi", {})
        self.spi_read_bit = spi.get("read_bit", 0x80)
        self.spi_increment_bit = spi.get("increment_bit")   # None: always auto-increment
        self.inputs = {}
        self.signals = {}        # input name -> (Signal, when it was set, its noise's salt): inputs that change by themselves
        self.used = None         # state -> uA*s drawn so far (None: its current is not known); None: nobody asks (simora/battery.py)
        self._now = 0.0          # virtual seconds, set by the runner before every slice
        self.lines = {}          # output line name -> level (interrupt / data-ready pins), see spec "lines"
        self._line_sent = {}
        self.lines_late = False              # True: the engine cannot show a line in the instant a bus write changes it (esp-emu)
        self._plans, self._plans_told = {}, set()   # line -> (level, at): changes that time brings, see plan_line
        # strict: the model keeps the datasheet timing a real part keeps (conversion times, busy periods,
        # stale data before the first conversion). The runner turns it off for boards marked lenient.
        self.strict = True
        self.warn = False        # board.timing: warn (T-061): what comes too early is done all the same, and told (too_early)
        self.told = {}           # what was too early -> [the sentence of the first time, how often]
        spi = (self.spec.get("bus") or {}).get("spi")
        self.i2c_max_hz = float(((self.spec.get("bus") or {}).get("i2c") or {}).get("max_hz", 0))   # the same for I2C
        self.spi_max_hz = float((spi or {}).get("max_hz", 0))   # the fastest SPI clock of the data sheet; 0: not given
        self.reset()

    @property
    def now(self) -> float:
        return self._now

    @now.setter
    def now(self, t: float):
        if self.used is not None and t > self._now:
            self._spend(t - self._now)
        self._now = t

    def too_early(self, until: float, what: str, real: str, at: float | None = None) -> bool:
        """Whether the part refuses, because it is not ready before `until` (virtual seconds). With `warn` it never does: the first time is told, "<what>
        <n> ms too early: a real part <real>". Ask only where a right driver never comes: one that looks at a busy bit first must see the true bit."""
        at = self.now if at is None else at
        if not self.strict or at >= until:
            return False
        if not self.warn:
            return True
        self.tell(what, until - at, real)
        return False

    def tell(self, what: str, early_s: float, real: str):
        if what in self.told:
            self.told[what][1] += 1
            return
        ms = early_s * 1000
        self.told[what] = [f"{what} {f'{ms:.1f}' if ms >= 0.1 else f'{ms:.3f}'} ms too early: a real part {real}", 1]

    # --- current (phase 28/02) ---
    def ua(self, state: str) -> float:
        """The typical current of the data sheet, `current:` in the model's YAML ([uA, where it stands])."""
        return self.spec["current"][state][0]

    def draws(self) -> list:
        """What the part draws from now on when nothing talks to it: [(state, uA, seconds it lasts), ..., (state, uA, None)]. uA None: not known."""
        return [("", None, None)]

    def _spend(self, dt: float):
        for state, ua, lasts in self.draws():
            d = dt if lasts is None else min(dt, lasts)
            self.used[state] = None if ua is None else (self.used.get(state) or 0.0) + ua * d
            dt -= d
            if dt <= 0:
                break

    # --- hooks for behaviour classes ---
    def on_reset(self):
        pass

    def on_write(self, addr: int, value: int):
        """Called after a byte was written to a writable address."""

    def on_read(self, addr: int) -> int:
        """The byte a read of addr returns (default: the register); side effects of reads go here.
        self.read_start is the register the current read began at: Renode's I2C bridge reads ahead
        (docs/lessons.md), so a read that began at a status register must not trigger the side effects of
        the data registers it ran over."""
        return self.regs[addr]

    def on_input(self, name: str, value):
        """Called after an input changed."""

    def i2c_read_nack(self) -> bool:
        """True: the part does not acknowledge a read now (e.g. a sensor still measuring). The engines NACK
        the address then; on one that cannot, the read goes on and the model answers what it would then."""
        return False

    def second_nack(self, address: int) -> bool:
        """True: the part does not answer on this one of its SECOND addresses now."""
        return False

    def second_write(self, address: int, data: bytes):
        pass

    def second_read(self, address: int, count: int) -> bytes:
        return b"\xff" * count

    i2c_refused = b""   # a write of just these bytes: the part does not acknowledge the last one (a reset command that takes effect at once)

    def i2c_stop(self):
        """The controller sent a STOP (a TCA9548A switches its channels here)."""

    def i2c_write_nack(self) -> bool:
        """True: nothing acknowledges a write to this address now (a part behind a closed I2C multiplexer channel, an
        EEPROM in its write cycle). QEMU's bridge (patch 0007) and Simora's I2C controllers for Renode
        (STM32 v1 and v2, LPI2C) ask at the address phase."""
        return False

    # --- state ---
    def reset(self):
        self.regs = bytearray(256)
        for r in self.spec.get("registers", []):
            reset = r.get("reset", 0)
            data = reset if isinstance(reset, list) else [reset]
            for i, b in enumerate(data):
                self.regs[r["addr"] + i] = b
        self.ptr = 0
        self.spi_select()
        self.on_reset()

    def on_power_up(self):
        """Called after a loss of power, when the KEEPS are back (a DAC loads its EEPROM)."""

    def power_cycle(self):
        """The part lost its power and got it back: registers and RAM from reset, KEEPS and the world around it (the inputs) as they were."""
        kept, inputs = {k: getattr(self, k) for k in self.KEEPS}, dict(self.inputs)
        self.reset()
        self.__dict__.update(kept)
        self.on_power_up()
        for name, v in inputs.items():
            self.inputs[name] = v
            self.on_input(name, v)

    def reg(self, name: str, size: int = 1) -> bytes:
        a = self.reg_addr[name]
        return bytes(self.regs[a:a + size])

    def set_line(self, name: str, level: int):
        self.lines[name] = int(level)
        self._plans.pop(name, None)
        if name in self._plans_told:         # the engine holds a change for later: this one takes its place
            self._plans_told.discard(name)
            self._line_sent.pop(name, None)

    def plan_line(self, name: str, level: int, at: float):
        """The line takes the level at a time to come. Said during a bus transfer, the engine changes the pin at that moment and not
        at the end of a slice; the model itself still calls set_line when the time has come (tick, update)."""
        self._plans[name] = (int(level), at)

    def next_change(self, name: str) -> float | None:
        """When the line changes by itself, None when nobody has to be told: no plan, or the engine knows of it."""
        plan = self._plans.get(name)
        return plan and plan[1]

    def line_plans(self) -> list:
        """(name, level, ns from now) of the planned changes that no engine has heard yet."""
        out = [(k, v, max(1, round((at - self.now) * 1e9))) for k, (v, at) in self._plans.items()]
        self._plans_told.update(self._plans)
        self._plans = {}
        return out

    def line_changes(self) -> list:
        """(name, level) of output lines that changed since the last call; the runner drives the pins."""
        out = [(k, v) for k, v in self.lines.items() if self._line_sent.get(k) != v]
        self._line_sent.update(self.lines)
        return out

    def tick(self):
        """Called by the runner between time slices: behaviour that depends on time passing."""

    def current_inputs(self) -> dict:
        """The inputs as the model reads them now: the ones set so far over the model's defaults."""
        return self.DEFAULTS | self.inputs

    def input_at(self, name: str, t: float) -> float:
        """The input at a moment (virtual seconds): a signal's value, held inside the input's range, else what is set."""
        if name not in self.signals:
            return self.current_inputs()[name]
        signal, since, salt = self.signals[name]
        lo, hi = self.spec["inputs"][name].get("range", [float("-inf"), float("inf")])
        return max(lo, min(hi, signal.at(t - since, salt)))

    def follow(self) -> bool:
        """The inputs that follow a signal take its value of now; True when one changed. Called where a bus transfer begins and between slices."""
        changed = False
        for name in self.signals:
            v = self.input_at(name, self.now)
            if v != self.inputs.get(name):
                self.inputs[name], changed = v, True
                self.on_input(name, v)
        return changed

    def set_input(self, name: str, value):
        spec = self.spec.get("inputs", {})
        if name not in spec:
            raise KeyError(f"{self.name} has no input {name!r}; inputs: {', '.join(spec)}")
        self.signals.pop(name, None)
        if isinstance(value, Signal):
            self.signals[name] = (value, self.now, list(spec).index(name))
            value = self.input_at(name, self.now)
        v = input_value(spec[name], f"{self.name}.{name}", value)
        self.inputs[name] = v
        self.on_input(name, v)

    # --- I2C register protocol: first written byte sets the pointer ---
    def i2c_write(self, data: bytes):
        if not data:
            return
        self._i2c_inc = self.auto_increment
        if self.i2c_increment_bit is not None:
            self._i2c_inc = bool(data[0] & self.i2c_increment_bit)
            self.ptr = data[0] & ~self.i2c_increment_bit & 0xFF
        else:
            self.ptr = data[0]
        self.read_start = self.ptr
        for b in data[1:]:
            a = self.ptr
            if self.access.get(a) in ("rw", "wo"):
                self.regs[a] = b
                self.on_write(a, b)
            if self._i2c_inc:
                self.ptr = (self.ptr + 1) & 0xFF

    def i2c_read(self, count: int) -> bytes:
        out = bytearray()
        inc = getattr(self, "_i2c_inc", self.auto_increment)
        for _ in range(count):
            a = self.ptr
            out.append(self.on_read(a) if self.access.get(a) in ("ro", "rw") else 0)
            if inc:
                self.ptr = (self.ptr + 1) & 0xFF
        return bytes(out)


    # --- SPI register protocol (most sensors): first byte = address | read bit [| increment bit] ---
    # Behaviour classes of devices with commands (flash, ADCs) override these three.
    def spi_select(self):
        """Chip select fell."""
        self._spi_first, self._spi_read, self._spi_inc = True, False, True

    def spi_exchange(self, byte: int) -> int:
        """One byte on MOSI in, the byte the device puts on MISO out."""
        if self._spi_first:
            self._spi_first = False
            self._spi_read = bool(byte & self.spi_read_bit)
            mask = 0xFF & ~self.spi_read_bit
            if self.spi_increment_bit is not None:
                self._spi_inc = bool(byte & self.spi_increment_bit)
                mask &= ~self.spi_increment_bit
            self.ptr = self.read_start = byte & mask
            return 0xFF
        a = self.ptr
        if self._spi_inc:
            self.ptr = (self.ptr + 1) & 0xFF
        if self._spi_read:
            return self.on_read(a) if self.access.get(a) in ("ro", "rw") else 0
        if self.access.get(a) in ("rw", "wo"):
            self.regs[a] = byte
            self.on_write(a, byte)
        return 0xFF

    def spi_deselect(self):
        """Chip select rose."""


def load(name: str, models_dir: Path = MODELS) -> RegisterDevice:
    if name.startswith("labwired."):          # LabWired device file, see simora/labwired.py
        from . import labwired
        return labwired.load(name.split(".", 1)[1])
    spec = yaml.safe_load((models_dir / f"{name}.yaml").read_text())
    file, _, cls = spec["behaviour"].partition(":")
    mod_spec = importlib.util.spec_from_file_location(f"simora_model_{name}", models_dir / file)
    mod = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(mod)
    return getattr(mod, cls)(spec)


def catalog(models_dir: Path = MODELS, proof: bool = True) -> list:
    """Every model's name, bus, inputs and fidelity (models/<name>.yaml), sorted by name. proof=False leaves out how far each is proven: that reads
    every scenario of the checkout (seconds), and the workbench's page does not show it."""
    from .proof import evidence, tier
    ev = evidence() if proof else {}
    out = []
    for f in sorted(models_dir.glob("*.yaml")):
        spec = yaml.safe_load(f.read_text())
        fid = spec.get("fidelity") or {}
        out.append({"name": spec["name"], "version": spec.get("version"), "bus": sorted(spec.get("bus", {})),
                    "inputs": sorted(spec.get("inputs", {})), "modelled": fid.get("modelled"),
                    "timing": fid.get("timing"), "not_modelled": fid.get("not_modelled", []),
                    **({"proof": tier(spec["name"], spec, ev)} if proof else {})})   # how far it is proven (simora/proof.py)
    return out


def catalog_markdown(cat: list) -> str:
    from .proof import summary
    rows = ["| Model | Bus | Inputs | Modelled | Timing | Not modelled | Proven |", "|---|---|---|---|---|---|---|"]
    for m in cat:
        rows.append(f"| {m['name']} | {', '.join(m['bus'])} | {', '.join(m['inputs']) or '-'} | {m['modelled']} | "
                    f"{m['timing']} | {'; '.join(m['not_modelled'])} | {summary(m['proof'])} |")
    return "\n".join(rows)


def at_address(address: int, models_dir: Path = MODELS) -> list:
    """The models that can have this I2C address."""
    specs = ((f.stem, yaml.safe_load(f.read_text())) for f in sorted(models_dir.glob("*.yaml")))
    return [name for name, spec in specs if address in ((spec.get("bus") or {}).get("i2c") or {}).get("addresses", [])]


def no_model(name: str, names: list) -> str:
    near = [n for n in names if name.lower() in n] or difflib.get_close_matches(name.lower(), names, 3, 0.5)
    return f"no model {name!r}" + (f"; names like it: {', '.join(near)} (another part may answer with another ID)" if near else "") + "; `simora models` lists them"


def describe(name: str, models_dir: Path = MODELS) -> str:
    """`simora models NAME`: the line for a scenario, what `set` takes, what is not simulated. KeyError with the nearest names."""
    names = sorted(f.stem for f in models_dir.glob("*.yaml"))
    if name.lower() not in names:
        raise KeyError(no_model(name, names))
    dev = load(name.lower(), models_dir)
    spi = False
    spec, fid, lines = dev.spec, dev.spec.get("fidelity") or {}, []
    for bus, b in spec["bus"].items():
        b = b or {}
        if bus == "i2c":
            how = f"bus: i2c0, address: 0x{b['addresses'][0]:02X}"
        elif bus == "spi":
            spi = True
            how = "bus: spi2, cs: GPIO10" + (", dc: GPIO3" if "dc" in b else "") + (", lines: {" + ", ".join(f"{k}: GPIO{4 + i}" for i, k in enumerate(b["lines"])) + "}" if "lines" in b else "")
        else:
            how = f"bus: {bus}, " + ("pins: {" + ", ".join(f"{k}: GPIO{4 + i}" for i, k in enumerate(b["pins"])) + "}" if "pins" in b else "pin: GPIO4")
        lines.append(f"- {{name: my_{spec['name'].split('_')[-1]}, model: {spec['name']}, {how}}}" +
                     (f"   # addresses: {', '.join(f'0x{a:02X}' for a in b['addresses'])}" if len(b.get("addresses", [])) > 1 else ""))
    out = [f"{spec['name']} on {' or '.join(spec['bus'])}. Under board: parts: (your own names, bus and pins)", *("  " + x for x in lines)]
    if "i2c" in spec["bus"]:
        out.append("i2c0 is the chip's I2C unit. A firmware that drives the wires by hand (software I2C): bus: i2c, with pins: {sda: .., scl: ..}.")
    if spi:
        out.append("spi2 is the chip's SPI unit, on the pins that the firmware gives it. A firmware that drives the wires by hand (software SPI): bus: spi, with pins: {sck: .., mosi: .., miso: ..}.")
    if ids := [r for r in spec.get("registers") or [] if re.search(r"who_am_i|model_id|^id$", r["name"]) and r.get("reset")]:
        out.append("Its identity: " + ", ".join(f"0x{r['reset']:02X} at register 0x{r['addr']:02X}" for r in ids) + ". A firmware that expects another one means another part.")
    if spec.get("inputs"):
        out.append("Inputs, for `set`:")
        at = {**dev.DEFAULTS, **(dev.current_inputs() if hasattr(dev, "current_inputs") else {})}
        for k, v in spec["inputs"].items():
            v = v or {}
            out.append(f"  {k}" + (f"  {v['range'][0]} to {v['range'][1]}" if "range" in v else f"  {v['type']}" if "type" in v else "") +
                       (f"  (until set: {f'{at[k]:g}' if isinstance(at[k], (int, float)) else repr(at[k])})" if k in at else ""))
    return "\n".join([*out, f"Simulated: {fid.get('modelled')}", f"Not simulated: {'; '.join(map(str, fid.get('not_modelled', []))) or '-'}"])
