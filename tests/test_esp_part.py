# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Pin sensors for esp-emulator (simora/engines/esp-part/pins.wasm), run by Node as the emulator would: levels in,
answers out. Expected times come from the models' own frames."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import check, model  # noqa: E402
from simora.engines import espemu  # noqa: E402
from simora.engines.espemu import EspEmu, fields, gpio_parts, num, packed, pin_sensors, sub  # noqa: E402
from simora.engines.renode import EngineError  # noqa: E402
from simora.keypad import Keypad  # noqa: E402

PART = Path(espemu.__file__).with_name("esp-part")
NODE = shutil.which("node")
HOST = """
const fs = require('fs');
const [wasm, steps] = [process.argv[1], JSON.parse(fs.readFileSync(0))];
WebAssembly.instantiate(fs.readFileSync(wasm)).then(({instance: {exports: x}}) => {
  const mem = () => new Uint8Array(x.memory.buffer, x.part_buffer(), x.part_buffer_len());
  const put = (h) => { const b = Buffer.from(h, 'hex'); mem().set(b); return b.length; };
  const get = (n) => Buffer.from(mem().slice(0, n)).toString('hex');
  const out = [];
  for (const [what, a, b] of steps) {
    if (what === 'config') { x.part_configure(put(a)); out.push([get(x.part_register())]); }
    if (what === 'input') { x.part_on_input(put(Buffer.from(a).toString('hex'))); out.push([]); }
    if (what === 'state') out.push([get(x.part_state())]);
    if (what === 'pins') {
      x.part_on_pins(BigInt(a), BigInt(b));
      const said = [];
      for (let n; (n = x.part_poll(BigInt(b))) > 0;) said.push(get(n));
      out.push(said);
    }
  }
  console.log(JSON.stringify(out));
});
"""
needs_node = pytest.mark.skipif(not NODE, reason="needs node")


def play(steps: list) -> list:
    r = subprocess.run([NODE, "-e", HOST, str(PART / "pins.wasm")], input=json.dumps(steps), capture_output=True, text=True, check=True)
    return [[bytes.fromhex(h) for h in said] for said in json.loads(r.stdout)]


def config(**pins) -> list:
    return ["config", b"".join(sub(1, sub(1, k.encode()) + num(2, v)) for k, v in pins.items()).hex(), 0]


def command(arm, *args) -> list:
    """The input line EspEmu sends for an arm_* call."""
    e, sent = EspEmu.__new__(EspEmu), []
    e._tell_part = lambda pin, text: sent.append(text.removeprefix("input "))
    getattr(e, arm)(*args)
    return ["input", sent[0], 0]


def pulse(msg: bytes) -> tuple:
    """(time, pin, first level, widths) of a PulseDrive."""
    m = fields(msg)
    p = fields(m[14])
    return m[1], p.get(1, 0), p.get(2, 0), packed(p[3])


def test_the_module_was_built_from_this_source():
    assert (PART / "pins.sha256").read_text().split()[0] == hashlib.sha256((PART / "pins.c").read_bytes()).hexdigest()


@needs_node
def test_dht_frame_follows_a_long_enough_start():
    m = model.load("dht22")
    f = m.frame()
    low, high, t = 0, 1 << 4, 10_000_000
    out = play([config(D=4), command("arm_wave", "GPIO4", f), ["pins", high, 0], ["pins", low, t], ["pins", high, t + f["min_low_ns"] - 1],
                ["pins", low, 2 * t], ["pins", high, 2 * t + f["min_low_ns"]], ["state", 0, 0]])
    assert out[4] == []                                      # 1 ns short of the start signal
    at, pin, first, widths = pulse(out[6][0])
    assert (at, pin, first) == (2 * t + f["min_low_ns"] + f["wait_ns"], 4, 0)
    bits = [f["bits"] >> (f["nbits"] - 1 - i) & 1 for i in range(f["nbits"])]
    want = [f["resp_low_ns"], f["resp_high_ns"]]
    for b in bits:
        want += [f["bit_low_ns"], f["high1_ns"] if b else f["high0_ns"]]
    assert widths == want + [f["end_low_ns"]]


@needs_node
def test_echo_rests_low_and_follows_the_trigger():
    e = model.load("hcsr04").echo()
    out = play([config(D=4, E=5), command("arm_echo", "GPIO4", "GPIO5", e), ["pins", 0, 0], ["pins", 1 << 4, 1000],
                ["pins", 0, 1000 + e["min_high_ns"]]])
    claim = fields(fields(fields(out[0][0])[3])[1])
    assert claim == {1: 1 << 5, 2: 1 << 4}                   # drives the echo, watches the trigger
    assert fields(fields(out[2][0])[6]) == {1: 5, 2: 0}
    assert pulse(out[4][0]) == (1000 + e["min_high_ns"] + e["delay_ns"], 5, 1, [e["width_ns"]])


class Wire:
    """A 1-Wire master with the datasheet's slot times; collects the steps and reads the answers."""

    def __init__(self, o):
        self.t, self.steps, self.reads = 1_000_000, [config(D=4), command("arm_onewire", "GPIO4", o), ["pins", 1 << 4, 0]], []

    def low(self, ns, slot=70_000):
        self.steps += [["pins", 0, self.t], ["pins", 1 << 4, self.t + ns]]
        self.t += slot

    def reset(self):
        self.low(480_000, 1_000_000)

    def write(self, *data):
        for b in data:
            for i in range(8):
                self.low(6_000 if b >> i & 1 else 60_000)

    def read(self, n):
        first = len(self.steps)
        for _ in range(8 * n):
            self.low(3_000)
        self.reads.append((first, n))

    def run(self):
        out = play(self.steps + [["state", 0, 0]])
        data = [bytes(sum((not out[at + 2 * (8 * k + i)]) << i for i in range(8)) for k in range(n)) for at, n in self.reads]
        return data, out


@needs_node
def test_ds18b20_presence_rom_and_conversion_time():
    m = model.load("ds18b20")
    m.set_input("temperature_c", 23.5)
    o = m.onewire()
    w = Wire(o)
    w.reset()
    w.write(0x33)
    w.read(8)
    w.reset()
    w.write(0xCC, 0x44)
    w.t += 700_000_000                                       # 12 bits: 750 ms
    w.read(1)
    w.t += 60_000_000
    w.read(1)
    w.reset()
    w.write(0xCC, 0xBE)
    w.read(9)
    (rom, busy, done, pad), out = w.run()
    assert pulse(out[4][0]) == (1_480_000 + 30_000, 4, 0, [120_000])   # presence within 15..60 us of the release
    assert rom == o["rom"]
    assert busy == b"\0" and done == b"\xFF"
    assert int.from_bytes(pad[:2], "little", signed=True) == o["temp16"] == 23.5 * 16
    from_model = 0
    for b in pad[:8]:                                        # Dallas CRC8, x^8 + x^5 + x^4 + 1
        for i in range(8):
            mix = (from_model ^ b >> i) & 1
            from_model = from_model >> 1 ^ (0x8C if mix else 0)
    assert pad[8] == from_model


@needs_node
def test_ds18b20_read_too_early_is_told():
    for wait_ms, told in ((400, True), (760, False)):
        for strict in (True, False):                         # lenient (`timing: warn`): the value is there, and it is told all the same
            m = model.load("ds18b20")
            m.set_input("temperature_c", 23.5)
            w = Wire(m.onewire() | {"strict": strict})
            w.reset()
            w.write(0xCC, 0x44)
            w.t += wait_ms * 1_000_000
            w.reset()
            w.write(0xCC, 0xBE)
            w.read(2)
            (value,), out = w.run()
            assert int.from_bytes(value, "little", signed=True) / 16 == (85 if told and strict else 23.5)
            state = out[-1][0]
            assert (b"n\x12\x03750" in state) == told        # of 750 ms; `e` is one more than the ms that passed, 0: nothing to tell


@needs_node
def test_ds18b20_counts_slots_between_a_one_and_a_zero():
    w = Wire(model.load("ds18b20").onewire())
    w.reset()
    w.low(30_000)
    _, out = w.run()
    assert b"v\x12\x011" in out[-1][0]


def levels(out: list) -> dict:
    """{pin: level} of the GpioDrives of one step."""
    return {d.get(1, 0): d.get(2, 0) for m in out if 6 in fields(m) for d in [fields(fields(m)[6])]}


@needs_node
def test_keypad_joins_the_held_keys_row_and_column():
    kp = Keypad()
    kp.set("6", 1)                                           # row 2, column 3
    rows, cols = [10, 11, 18, 19], [20, 21, 22, 23]
    pins = {str(i): p for i, p in enumerate(rows + cols)}
    high = sum(1 << p for p in rows + cols)
    names = [[f"GPIO{p}" for p in side] for side in (rows, cols)]
    out = play([config(**pins), command("arm_keypad", 0, *names, kp.mask()), ["pins", high, 0],
                *[["pins", high & ~(1 << r), 1000 * (i + 1)] for i, r in enumerate(rows)],
                ["pins", high & ~(1 << 22), 9000]])
    seen, held = [], {}
    for step in out[2:]:
        held.update(levels(step))
        seen.append({p for p, v in held.items() if not v})
    assert seen == [set(), set(), {22}, set(), set(), {11}]  # its row pulls its column, and the other way round


@needs_node
def test_multiplexer_puts_the_selected_channel_on_sig():
    sel, volts = [10, 11, 18], [0.1 * (i + 1) for i in range(8)]
    out = play([config(**{str(i): p for i, p in enumerate(sel)}, E=3),
                command("arm_amux", 0, [f"GPIO{p}" for p in sel], "GPIO3", volts),
                *[["pins", sum(1 << p for i, p in enumerate(sel) if ch >> i & 1), 1000 * ch] for ch in range(8)]])
    said = [fields(fields(step[0])[13]) for step in out[2:]]
    assert said == [{1: 3, 2: round(v * 1000)} for v in volts]


@needs_node
def test_tm1637_acknowledges_the_ninth_clock():
    clk, dio = 1 << 18, 1 << 19
    seq = [clk | dio, clk, 0]                                # start: DIO falls while CLK is high
    for _ in range(8):
        seq += [dio, dio | clk, dio]                         # eight ones
    seq += [dio | clk, dio]                                  # the ninth clock, DIO let go
    out = play([config(**{"0": 18, "1": 19}), command("arm_tm1637", "GPIO18", "GPIO19"),
                *[["pins", v, 5000 * i] for i, v in enumerate(seq)]])[2:]
    said = [(i, levels(step)[19]) for i, step in enumerate(out) if step]
    assert said == [(len(seq) - 3, 0), (len(seq) - 1, 1)]    # low from the 8th falling clock to the 9th


def test_workbench_parts_get_their_pins_in_order():
    pad = {"name": "k", "type": "keypad", "pins": {"c1": "GPIO20", "r1": "GPIO10", "r2": "GPIO11", "c2": "GPIO21"}}
    mux = {"name": "m", "type": "amux8", "pins": {"s0": "GPIO1", "s1": "GPIO2", "s2": "GPIO4", "sig": "GPIO3"}}
    lamp = {"name": "l", "type": "led", "pin": "GPIO5"}
    assert gpio_parts({"gpio_parts": [pad, mux, lamp]}) == {10: {"0": 10, "1": 11, "2": 20, "3": 21},
                                                            1: {"0": 1, "1": 2, "2": 4, "E": 3}}
    with pytest.raises(EngineError, match="faster"):
        gpio_parts({"gpio_parts": [{"name": "s", "type": "shift165", "pins": {"clk": "GPIO1"}}]})


def test_clocked_sensors_are_refused():
    board = {"parts": [{"name": "s", "model": "hx711", "bus": "pin", "pins": {"sck": "GPIO4", "dout": "GPIO5"}}]}
    with pytest.raises(EngineError, match="faster"):
        pin_sensors(board)
    said = check._esp_emu({"engine": "esp-emu", "machine": "esp32c6", **board}, {})
    assert any("hx711 is clocked faster" in s for s in said)
