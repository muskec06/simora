# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Every pin the workbench offers, as input, output, analog input and PWM: python checks/pin_matrix.py [--boards a,b] [--roles in,out,adc,pwm] [--json FILE].

For each board and role: the pins that Verino's solver accepts (as a user who types the pin), in groups; one small app a group, built and run
as the page does. A pin passes when
  in   the button on it, released before the firmware starts, gives one falling interrupt per press
  out  it goes high and low when the firmware says so
  adc  the firmware reads the millivolts put on it, each pin another value (within 2 % of full scale)
  pwm  duty and frequency are the ones the firmware asked for, each pin another duty (within 1 % of the period, 1 % of the frequency)
Prints one line per board and role with the pins that failed; exit code 1 if any did. Needs the engines and Verino (scripts/env.sh)."""
import argparse, asyncio, json, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import BOARDS  # noqa: E402
from simora.appparts import resolve_parts  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402
from simora.hwcatalog import board_data  # noqa: E402
from simora.samd21 import table as samd21_table  # noqa: E402
from simora.serve import _handle_client_message  # noqa: E402

TYPE = {"in": "button", "out": "led", "adc": "pot", "pwm": "fan"}
SIZE = {"in": 8, "out": 8, "adc": 8, "pwm": 4}
HZ = 1000
PIN = re.compile(r"^(?:P[A-H]\d+|P\d\.\d+|GPIO\d+_IO\d+)$")


def board_pins(board: str) -> list:
    d, out = board_data(BOARDS[board]["verino"]), []
    for row in [*d["header"].values(), *d["morpho"].values()]:
        for e in row:
            name = str(e).split(":")[-1]
            name = f"GPIO{name}" if name.isdigit() else name
            if (PIN.match(name) or re.match(r"^GPIO\d+$", name)) and name not in out and name not in d["taken"] and name[4:] not in d["taken"]:
                out.append(name)
    if not out:   # a board file without its header: the chip's pins, less what the file says is taken
        from simora.hwcatalog import _pins_module
        out = [f"GPIO{n}" for n in sorted(_pins_module().load_board(BOARDS[board]["verino"]).gpio)]
    return out


def groups(board: str, role: str) -> list:
    """Lists of pins that fit into one app; a pin the solver refuses alone is not offered at all."""
    def parts(pins):
        return [{"name": f"p{i}", "type": TYPE[role], "pin": p} for i, p in enumerate(pins)]

    def fits(pins):
        if role == "in" and BOARDS[board]["board"].get("platform", "").startswith("samd21:"):
            lines = [samd21_table()[p].get("A", "") for p in pins]
            if "NMI" in lines or len(set(lines)) < len(pins):   # PA8 has no interrupt line of its own; the others share 16
                return False
        elif role == "in" and BOARDS[board]["board"]["engine"] == "renode" and pins[0][:2] in ("PA", "PB", "PC", "PD", "PE", "PF", "PG", "PH") \
                and len({p[2:] for p in pins}) < len(pins):
            return False   # one EXTI line per pin number
        try:
            resolve_parts(board, parts(pins))
            return True
        except ValueError:
            return False
    out = []
    for pin in board_pins(board):
        if not fits([pin]):
            continue
        for g in out:
            if len(g) < SIZE[role] and fits([*g, pin]):
                g.append(pin)
                break
        else:
            out.append([pin])
    return out


def value(i: int, n: int) -> float:
    return round(0.15 + 0.6 * i / max(1, n - 1), 3)   # of 3.3 V, or a duty: apart from each other, inside every ADC's range


def app(role: str, n: int) -> str:
    lines = ["#include <verino.h>", '#include "pins.h"']
    for i in range(n):
        lines.append({"in": f"vr::Pin p{i}{{pins::P{i}, vr::InputPullup}}; volatile int n{i} = 0;", "out": f"vr::Pin p{i}{{pins::P{i}, vr::Output}};",
                      "adc": f"vr::AnalogIn p{i}{{pins::P{i}}};", "pwm": f"vr::Pwm p{i}{{pins::P{i}, {HZ}}};"}[role])
    lines.append("VR_APP() {")
    for i in range(n):
        lines.append({"in": f"  p{i}.on_falling([] {{ n{i} = n{i} + 1; }});", "pwm": f"  p{i}.set_duty_permille({round(1000 * value(i, n))});"}.get(role, ""))
    lines += ['  vr::log::info("up");', "  for (;;) {"]
    for i in range(n):
        lines.append({"in": f'    vr::log::info("in {i} = %d", n{i});', "out": f"    p{i}.high(); vr::delay_ms(5); p{i}.low(); vr::delay_ms(5);",
                      "adc": f'    vr::log::info("adc {i} = %d", int(p{i}.read_mv().value_or(0)));', "pwm": ""}[role])
    return "\n".join([*lines, "    vr::delay_ms(100);", "  }", "}", ""])


def together(events: list, pin: str, pins: list) -> str:
    """A pin of the app that is high while `pin` is (each is high alone, one after the other), or ""."""
    now = dict.fromkeys(pins, 0)
    for name, level, vt, *_ in events:
        if name in now and vt > 0.05:   # past the start, where a board's own circuit may hold a pin
            now[name] = level
            if now[pin] and (other := next((q for q in pins if q != pin and now[q]), None)):
                return other
    return ""


async def run_group(board: str, role: str, pins: list, pool: BuildPool) -> dict:
    """{pin: what went wrong} ("" for a pin that passed)."""
    msgs, n = [], len(pins)
    with tempfile.TemporaryDirectory(prefix="simora-pins-") as tmp:
        bench = Bench(Path(tmp), pool, msgs.append)
        try:
            r = await bench.build_run(board, {"src/app.cpp": app(role, n)}, [{"name": f"p{i}", "type": TYPE[role], "pin": p} for i, p in enumerate(pins)])
            if not r["ok"]:
                return dict.fromkeys(pins, f"no run: {str(r.get('errors') or r.get('error'))[:160]}")
            if role == "adc":
                for i in range(n):
                    _handle_client_message(bench.sess, json.dumps({"t": "part", "name": f"p{i}", "value": value(i, n)}))
            await bench.wait_vt(1.0)
            if role == "in":
                for i in range(n):
                    for k in range(i + 1):   # i + 1 presses: a pin that hears its neighbour shows
                        for v in (1, 0):
                            _handle_client_message(bench.sess, json.dumps({"t": "part", "name": f"p{i}", "value": v}))
                            await bench.wait_vt(0.06)
            await bench.wait_vt(1.0)
            run, out = bench.sess.run, {}
            last = {m[1]: int(m[2]) for _, line in run.uart if (m := re.search(r"(?:in|adc) (\d+) = (-?\d+)", line))}
            pwm = {m["pin"]: m for m in msgs if m.get("t") == "pwm"}
            said = "; ".join(line for _, line in run.uart if line.startswith(("[E]", "[W]")))[:120] or str(bench.sess.error or "")
            for i, p in enumerate(pins):
                why = ""
                if role == "in" and last.get(str(i)) != i + 1:
                    why = f"{last.get(str(i))} interrupts for {i + 1} presses"
                elif role == "adc" and abs(last.get(str(i), -999) - 3300 * value(i, n)) > 66:
                    why = f"{last.get(str(i))} mV for {3300 * value(i, n):.0f}"
                elif role == "out" and not {0, 1} <= {e[1] for e in run.pin_events if e[0] == p and e[2] > 0}:
                    why = "does not go high and low"
                elif role == "out" and (other := together(run.pin_events, p, pins)):
                    why = f"goes high with {other}"
                elif role == "pwm":
                    m = pwm.get(p) or {"duty_pct": 0, "hz": 0}
                    if abs(m["duty_pct"] - 100 * value(i, n)) > 1 or abs(m["hz"] - HZ) > HZ / 100:
                        why = f"{m['duty_pct']} % at {m['hz']} Hz for {100 * value(i, n):.0f} % at {HZ} Hz"
                errs = [m["error"] for m in msgs if m.get("t") == "error" and p in str(m)]
                out[p] = why and "; ".join(filter(None, [why, *errs[:1], said]))
            return out
        finally:
            await bench.stop_session()


def table(result: dict) -> str:
    """docs/pins.md: how many pins of each board passed, by role."""
    head = ("# Pins checked in the simulator", "",
            "Written by `python3 checks/pin_matrix.py --table docs/pins.md`; do not edit. Each pin that the workbench offers ran once: as an input",
            "with an interrupt (presses counted), as an output (blinks in its own rhythm), as an ADC input (0.5 to 2.5 V, within 66 mV) and as a PWM",
            "output (1 kHz, frequency and duty). Checked against the formulas, not against real boards. PA8 of the Arduino Zero has no interrupt: not among its inputs.", "",
            "| Board | Input | Output | ADC | PWM |", "|---|---:|---:|---:|---:|")
    def cell(pins: dict) -> str:
        bad = [p for p, why in pins.items() if why]
        return f"{len(pins) - len(bad)}" + (f" of {len(pins)}, not {', '.join(sorted(bad))}" if bad else "")
    rows = [f"| {BOARDS[b]['label'] if 'label' in BOARDS[b] else b} | " + " | ".join(cell(result[b].get(r, {})) for r in ("in", "out", "adc", "pwm")) + " |"
            for b in sorted(result)]
    return "\n".join([*head, *rows, ""])


def read(logs: list) -> dict:
    """{board: {role: {pin: why it failed or ""}}} from the output of earlier runs; a log names the pins that failed only."""
    result, last = {}, None
    for line in "\n".join(f.read_text(errors="replace") for f in logs).splitlines():
        if m := re.search(r"(?:^|Z )(?:ok|FAIL) +(\S+) (in|out|adc|pwm): (\d+) of \d+ pins", line):
            last = result.setdefault(m[1], {})[m[2]] = {f"#{k}": "" for k in range(int(m[3]))}
        elif last is not None and (m := re.search(r"(?:^|Z ) {7}(\S+): (.+)$", line)):
            last[m[1]] = m[2]
        else:
            last = None
    return result


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boards", default=",".join(BOARDS))
    ap.add_argument("--roles", default="in,out,adc,pwm")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--table", type=Path, help="write the result as docs/pins.md (only with every board and role)")
    ap.add_argument("--read", type=Path, nargs="*", help="make the table from the output of earlier runs (Actions logs too)")
    a = ap.parse_args()
    if a.read:
        a.table.write_text(table(read(a.read)))
        return 0
    pool, gate, result = BuildPool(), asyncio.Semaphore(a.jobs), {}

    async def one(board, role):
        async def group(g):
            async with gate:
                return await run_group(board, role, g, pool)
        t0, res = time.time(), {}
        for got in await asyncio.gather(*(group(g) for g in groups(board, role))):
            res.update(got)
        bad = {p: w for p, w in res.items() if w}
        result.setdefault(board, {})[role] = res
        print(f"{'FAIL' if bad else 'ok  '} {board} {role}: {len(res) - len(bad)} of {len(res)} pins ({time.time() - t0:.0f} s)"
              + "".join(f"\n       {p}: {w}" for p, w in bad.items()), flush=True)
    await asyncio.gather(*(one(b, r) for b in a.boards.split(",") for r in a.roles.split(",")))
    if a.json:
        a.json.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    if a.table:
        a.table.write_text(table(result))
    pins = [w for b in result.values() for r in b.values() for w in r.values()]
    print(f"pins: {len(pins)} checked, {sum(map(bool, pins))} failed")
    return 1 if any(pins) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
