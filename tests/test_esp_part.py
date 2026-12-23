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
from simora.engines.espemu import EspEmu, fields, num, packed, pin_sensors, sub  # noqa: E402
from simora.engines.renode import EngineError  # noqa: E402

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
def test_ds18b20_counts_slots_between_a_one_and_a_zero():
    w = Wire(model.load("ds18b20").onewire())
    w.reset()
    w.low(30_000)
    _, out = w.run()
    assert b"v\x12\x011" in out[-1][0]


def test_clocked_sensors_are_refused():
    board = {"parts": [{"name": "s", "model": "hx711", "bus": "pin", "pins": {"sck": "GPIO4", "dout": "GPIO5"}}]}
    with pytest.raises(EngineError, match="faster"):
        pin_sensors(board)
    said = check._esp_emu({"engine": "esp-emu", "machine": "esp32c6", **board}, {})
    assert any("hx711 is clocked faster" in s for s in said)
