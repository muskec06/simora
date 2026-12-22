# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The parity kit (parity/README.md): one firmware on a board and in Simora, the two logs side by side.

    python checks/parity.py run esp32 --fitted bmp280,ds18b20 --ref temperature_c=22.5+-0.5   # at the board
    python checks/parity.py compare parity/out/<run>     # later or elsewhere: needs the engines, not the board
    python checks/parity.py dry [board ...]              # no board: Simora in its place, with twins that must differ
    python checks/parity.py wiring                       # writes WIRING.md, BOM.csv and wiring.csv of every board

run: uploads parity/app, reads the port for a whole run and keeps the raw log with the firmware's files; then
compares, if the engine is set up. compare: Simora runs the *kept* firmware with models set to what the person
measured (--ref), and every quantity is judged with the datasheet tolerances of parity/parts.yaml.
A value without a reference is listed as "not compared", never as equal.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "checks")]
KIT = ROOT / "parity"
BOARDS = ("esp32", "esp32c3", "blackpill")
ROUNDS = 10          # kRounds in parity/app/src/app.cpp
FILES = ("firmware.elf", "firmware.bin", "bootloader.bin", "partitions.bin")


def kit(board: str) -> dict:
    return yaml.safe_load((KIT / board / "kit.yaml").read_text())


def part_specs() -> dict:
    return yaml.safe_load((KIT / "parts.yaml").read_text())


# ------------------------------------------------------------------ a log

def parse(log: str) -> dict | None:
    """The first whole run in a log: {"clock", "scan", "parts": {name: state}, "rows": {name: [{quantity: value} or
    None]}, "lines"}; None when no run is complete."""
    lines = [m.group(1).strip() for ln in log.splitlines() if (m := re.search(r"\b(PAR .*)$", ln.rstrip("\r")))]
    run = None
    for ln in lines:
        if ln == "PAR begin":
            run = {"clock": None, "scan": [], "parts": {}, "rows": {}, "lines": []}
        if run is None:
            continue
        run["lines"].append(ln)
        w = ln.split()[1:]
        if w == ["done"]:
            return run
        try:
            if w[0] == "clock":
                run["clock"] = {k: int(v) for k, v in (x.split("=") for x in w[1:])}
            elif w[0] == "scan":
                run["scan"] = [int(x, 16) for x in w[1:]]
            elif w[0] == "part":
                run["parts"][w[1]] = w[2]
            elif len(w) > 2 and w[1].startswith("r="):
                run["rows"].setdefault(w[0], []).append(
                    None if w[2] == "none" else {k: float(v) for k, v in (x.split("=") for x in w[2:])})
        except (ValueError, IndexError):
            run["lines"][-1] += "   <- damaged line, not used"
    return None


def parse_refs(text: str | None) -> dict:
    """"temperature_c=22.5+-0.5,distance_cm=50" -> {name: (value, uncertainty)}."""
    out = {}
    for item in filter(None, (text or "").split(",")):
        m = re.fullmatch(r"\s*(\w+)=(-?[\d.]+)(?:\+-([\d.]+))?\s*", item)
        if not m:
            raise SystemExit(f"parity: --ref {item!r}: write name=value or name=value+-uncertainty")
        out[m.group(1)] = (float(m.group(2)), float(m.group(3) or 0))
    known = {v["ref"] for s in part_specs().values() for v in s["values"].values() if "ref" in v}
    if set(out) - known:
        raise SystemExit(f"parity: unknown reference {', '.join(sorted(set(out) - known))}; one of {', '.join(sorted(known))}")
    return out


# ------------------------------------------------------------------ the comparison

def allowed(rule: dict, refs: dict) -> tuple:
    """(how far the board may be from Simora, why) for one quantity; (None, why) without a reference."""
    if "ref" in rule and rule["ref"] not in refs:
        return None, f"no reference: give --ref {rule['ref']}=<value>"
    value, unsure = refs[rule["ref"]] if "ref" in rule else (rule["is"], 0)
    terms = [(a, why) for a, why in rule["within"]] + [(share * abs(value), why) for share, why in rule.get("relative", [])]
    if unsure:
        terms.append((unsure, "the reference's own uncertainty"))
    return sum(a for a, _ in terms), "; ".join(f"{a:g}: {why}" for a, why in terms)


def compare(board: dict, sim: dict, fitted: list, refs: dict, specs: dict) -> list:
    """Rows of {what, board, simora, allowed, verdict: equal | different | not compared, why}."""
    rows = []

    def add(what, b, s, ok, limit="", why=""):
        rows.append({"what": what, "board": b, "simora": s, "allowed": limit, "why": why,
                     "verdict": "not compared" if ok is None else "equal" if ok else "different"})

    def clock_ok(c):
        return bool(c) and abs(c["ticks"] - c["ms"]) <= 2
    b, s = board["clock"], sim["clock"]
    add("timer interrupts in 1 s of millis()", *(f"{c['ticks']} in {c['ms']} ms" if c else "no line" for c in (b, s)),
        clock_ok(b) and clock_ok(s), "2 ticks", "one tick may fall outside at each end")
    want = sorted(specs[p]["address"] for p in fitted if specs[p]["bus"] == "i2c")

    def seen(run):
        return " ".join(f"0x{a:02x}" for a in run["scan"]) or "none"
    add("I2C addresses of the fitted parts", seen(board), seen(sim),
        all(a in run["scan"] for run in (board, sim) for a in want), "", "each must acknowledge on both sides")
    extra = sorted(set(board["scan"]) - set(sim["scan"]) - set(want))
    if extra:
        add("other I2C devices on the board", " ".join(f"0x{a:02x}" for a in extra), "not simulated", None, "",
            "a module may carry a second chip, or a part was left out of --fitted")
    for name in sorted(n for n, state in board["parts"].items() if state == "ok" and n not in fitted):
        add(f"{name}: answers", "ok", "not simulated", False, "", "the board has a part that --fitted does not name")
    for name in fitted:
        spec = specs[name]
        states = [run["parts"].get(name, "absent") for run in (board, sim)]
        add(f"{name}: answers", *states, states == ["ok", "ok"])
        if states != ["ok", "ok"]:
            continue
        got = [[r for r in run["rows"].get(name, []) if r] for run in (board, sim)]
        add(f"{name}: readings", *(f"{len(g)} of {ROUNDS}" for g in got), all(len(g) == ROUNDS for g in got))
        if not all(got):
            continue
        for q, rule in spec["values"].items():
            col = [[r[q] for r in g if q in r] for g in got]
            if not all(col):
                add(f"{name}: {q}", *("missing" if not c else "present" for c in col), False)
                continue
            mid = [statistics.median(c) for c in col]
            limit, why = allowed(rule, refs)
            text = [f"{m:g}" + (f" ({min(c):g}..{max(c):g})" if min(c) != max(c) else "") for m, c in zip(mid, col)]
            if limit is None:
                add(f"{name}: {q}", text[0], "-", None, "", why)
            else:
                add(f"{name}: {q}", *text, abs(mid[0] - mid[1]) <= limit + 1e-9, f"+-{limit:g}", why)
        for q, rule in spec.get("times", {}).items():
            top = [max((r[q] for r in g if q in r), default=None) for g in got]
            add(f"{name}: {q}", *("missing" if t is None else f"{t:g}" for t in top),
                all(t is not None and t <= rule["max"] for t in top), f"at most {rule['max']}", rule["source"])
    return rows


# ------------------------------------------------------------------ Simora's half

def model_inputs(name: str, refs: dict, specs: dict) -> dict:
    out = {}
    for k, v in specs[name]["inputs"].items():
        if not isinstance(v, dict):
            out[k] = v
        elif v["ref"] in refs:
            out[k] = refs[v["ref"]][0] * v.get("times", 1)
    return out


def simulate(board: str, firmware: Path, on_bus: dict, out: Path) -> str:
    """Runs the firmware in Simora with the parts {name: model inputs}; returns the serial log."""
    k = kit(board)
    sim = dict(k["sim"])
    i2c = sim.pop("i2c")
    parts = []
    for p in k["parts"]:
        if p["name"] in on_bus:
            q = dict(p, bus=i2c if "address" in p else "pin")
            parts.append(dict(q, set=on_bus[p["name"]]) if on_bus[p["name"]] else q)
    out.mkdir(parents=True, exist_ok=True)
    (out / "scenario.yaml").write_text(yaml.safe_dump({
        "board": {"name": f"{board}-parity", **sim, "parts": parts}, "firmware": str(firmware.resolve()),
        "timeout": "60s", "steps": [{"expect": {"uart": "PAR done", "within": "55s"}}]}, sort_keys=False))
    r = subprocess.run([sys.executable, "-m", "simora", "run", str(out / "scenario.yaml"), "--out", str(out)], cwd=ROOT,
                       capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(ROOT)))
    report = json.loads((out / "report.json").read_text()) if (out / "report.json").exists() else {"error": r.stderr[-400:]}
    if report.get("result") != "pass":
        raise SystemExit(f"parity: Simora's run did not end: {report.get('error') or report.get('steps')} (see {out})")
    return (out / "uart.log").read_text(errors="replace")


# ------------------------------------------------------------------ the report

def report_md(rep: dict) -> str:
    dry = rep["source"] == "simora"
    head = "Parity dry run" if dry else "Parity run"
    lines = [f"# {head}: {rep['board']}", "",
             f"- Result: **{rep['result']}**",
             "- Left side: " + ("**Simora in the place of the board.** This dry run tests the kit; it says nothing about a "
                                "real board." if dry else f"the board, read from {rep.get('port') or 'its serial port'}"),
             f"- Date: {rep['date']}; Simora {rep['simora']}; firmware {rep['firmware_sha256'][:16]} on both sides",
             f"- Fitted: {', '.join(rep['fitted']) or 'no parts'}",
             "- References: " + (", ".join(f"{k} = {v:g}" + (f" +- {u:g}" if u else "") for k, (v, u) in rep["refs"].items())
                                 or "none given"), ""]
    diff = [r for r in rep["rows"] if r["verdict"] == "different"]
    lines += ["## Differences", ""] + ([f"- {r['what']}: {r['board']} against {r['simora']}"
                                        + (f" (allowed {r['allowed']})" if r["allowed"] else "") for r in diff] or ["None."])
    left = [r["what"] for r in rep["rows"] if r["verdict"] == "not compared"]
    if left:
        lines += ["", "Not compared: " + ", ".join(left) + "."]
    side = "Dry run" if dry else "Board"
    lines += ["", "## Every quantity", "", f"| Quantity | {side} | Simora | Allowed | Verdict | Basis |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['what']} | {r['board']} | {r['simora']} | {r['allowed']} | {r['verdict']} | {r['why']} |" for r in rep["rows"]]
    lines += ["", "Values are medians of the rounds (lowest..highest); times are the longest seen.", "",
              "## The lines side by side", "", f"{side}, then Simora (`=` when both are the same text).", "", "```"]
    b, s = rep["lines"]["board"], rep["lines"]["simora"]
    for key in dict.fromkeys(map(_key, b + s)):
        x, y = (next((ln for ln in side_lines if _key(ln) == key), "(no such line)") for side_lines in (b, s))
        lines += [f"= {x}"] if x == y else [f"< {x}", f"> {y}"]
    return "\n".join(lines + ["```"]) + "\n"


def _key(line: str) -> str:
    """What a line is about, without its numbers: the same line on both sides has the same key."""
    w = line.split()
    return " ".join(w[:3] if len(w) > 2 and (w[1] == "part" or w[2].startswith("r=")) else w[:2])


def simora_half(board: str, fitted: list, refs: dict, firmware: Path, out: Path) -> str:
    specs = part_specs()
    return simulate(board, firmware, {n: model_inputs(n, refs, specs) for n in fitted}, out)


def judge(run: Path, firmware: Path, sim_log: str | None = None) -> dict:
    """Runs Simora with a kept run's firmware and references, writes REPORT.md and report.json into the run.
    sim_log: Simora's half when it has already run (the dry run's cases share one)."""
    from simora import __version__
    import hwcheck_sim
    meta = json.loads((run / "meta.json").read_text())
    specs, refs = part_specs(), {k: tuple(v) for k, v in meta["refs"].items()}
    board_log = (run / "serial.log").read_text(errors="replace")
    if sim_log is None:
        sim_log = simora_half(meta["board"], meta["fitted"], refs, firmware, run / "simora")
    board, sim = parse(board_log), parse(sim_log)
    if not board or not sim:
        raise SystemExit(f"parity: no whole run in {'the board log' if not board else 'Simora log'} ({run}); "
                         "the lines from \"PAR begin\" to \"PAR done\" are needed")
    rows = compare(board, sim, meta["fitted"], refs, specs)
    hw, spec = hwcheck_sim.hwcheck_module(), yaml.safe_load((KIT / "app" / "hwcheck.yaml").read_text())
    bad = [[f"{c['name']}: {c['evidence'][:1]}" for c in hw.evaluate(spec, log) if not c["ok"]] for log in (board_log, sim_log)]
    rows.append({"what": "no crash, watchdog or error line", "board": "; ".join(bad[0]) or "none", "allowed": "",
                 "simora": "; ".join(bad[1]) or "none", "verdict": "different" if any(bad) else "equal",
                 "why": "parity/app/hwcheck.yaml, by Verino's tools/hwcheck.py"})
    rep = {**meta, "simora": __version__, "rows": rows, "lines": {"board": board["lines"], "simora": sim["lines"]},
           "result": "different" if any(r["verdict"] == "different" for r in rows) else "equal"}
    (run / "report.json").write_text(json.dumps(rep, indent=1) + "\n")
    (run / "REPORT.md").write_text(report_md(rep))
    return rep


def new_run(run: Path, board: str, source: str, fitted: list, refs: dict, firmware: Path, log: str, **more) -> Path:
    run.mkdir(parents=True, exist_ok=True)
    (run / "serial.log").write_text(log)
    (run / "meta.json").write_text(json.dumps({
        "format": 1, "board": board, "source": source, "date": time.strftime("%Y-%m-%d %H:%M"), "fitted": fitted, "refs": refs,
        "firmware_sha256": hashlib.sha256(firmware.read_bytes()).hexdigest(), **more}, indent=1) + "\n")
    return run


# ------------------------------------------------------------------ at the board

def engine_ready(board: str) -> bool:
    var = {"esp32": "QEMU_XTENSA", "esp32c3": "QEMU_RISCV32", "blackpill": "RENODE"}[board]
    return bool(os.environ.get(var))


def verino_env() -> None:
    os.environ.setdefault("VERINO_DIR", str((ROOT.parent / "verino").resolve()))
    os.environ.setdefault("VERINO_DRIVERS_DIR", str((ROOT.parent / "verino-drivers").resolve()))


def at_the_board(a) -> int:
    import hwcheck_sim
    verino_env()
    hw, k, specs = hwcheck_sim.hwcheck_module(), kit(a.board), part_specs()
    fitted = [p for p in (a.fitted or "").split(",") if p]
    if set(fitted) - set(specs):
        raise SystemExit(f"parity: --fitted takes {', '.join(specs)}")
    refs, env = parse_refs(a.ref), a.env or k["env"]
    serial = hw.serial_module()
    port = hw.pick_port(serial, a.port)
    if not a.no_upload:
        hw.upload(KIT / "app", env, False)
    build = KIT / "app" / ".pio" / "build" / env
    if not (build / "firmware.elf").exists():
        raise SystemExit(f"parity: {build} has no firmware.elf; run once without --no-upload")
    run = KIT / "out" / f"{a.board}-{time.strftime('%Y%m%d-%H%M%S')}"
    (run / "firmware").mkdir(parents=True)
    for f in FILES:
        if (build / f).exists():
            shutil.copy2(build / f, run / "firmware" / f)
    spec = hw.load_spec(KIT / "app")
    print(f"parity: reading {port} for {spec['seconds']} s; press the board's reset button if nothing appears")
    log = hw.capture(serial, port, spec["seconds"], spec, reset=env.startswith("esp"))
    new_run(run, a.board, "board", fitted, refs, run / "firmware" / "firmware.elf", log, port=port)
    if not parse(log):
        print(f"parity: no whole run in the log ({run / 'serial.log'}); check the console wiring and try again")
        return 2
    if not engine_ready(a.board):
        print(f"parity: the board's half is in {run}. Where the engines are: python checks/parity.py compare {run}")
        return 0
    return show(judge(run, run / "firmware" / "firmware.elf"), run)


def show(rep: dict, run: Path) -> int:
    print(report_md(rep).split("## Every quantity")[0] + f"Report: {run / 'REPORT.md'}")
    return 0 if rep["result"] == "equal" else 1


# ------------------------------------------------------------------ without a board

DRY_REFS = {"temperature_c": (22.5, 0.5), "pressure_hpa": (1008.0, 1.0), "humidity_pct": (48.0, 3.0), "distance_cm": (50.0, 0.5)}


def shifted(name: str, refs: dict, specs: dict, share: float) -> dict:
    """A part's model inputs moved by `share` of what each quantity may differ: another specimen of the same part."""
    out = model_inputs(name, refs, specs)
    for k, v in specs[name]["inputs"].items():
        q = next((q for q, r in specs[name]["values"].items() if (r.get("ref") == v["ref"] if isinstance(v, dict) else q == k)), None)
        if q:
            out[k] += share * allowed(specs[name]["values"][q], refs)[0] * (v.get("times", 1) if isinstance(v, dict) else 1)
    return out


def dry(boards: list, out: Path) -> int:
    from simora.build import BuildPool
    verino_env()
    specs, everything = part_specs(), list(part_specs())
    near = {n: shifted(n, DRY_REFS, specs, 0.5) for n in everything}
    # case -> (the parts in the place of the board, the quantities that must be reported as different)
    cases = {"dry": (near, set()),
             "twin-warm": ({**near, "ds18b20": shifted("ds18b20", DRY_REFS, specs, 2)}, {"ds18b20: temperature_c"}),
             "twin-missing": ({n: v for n, v in near.items() if n != "bmp280"},
                              {"bmp280: answers", "I2C addresses of the fitted parts"})}
    failed = []

    def one(job):
        board, case, firmware = job
        inputs, want = cases[case]
        run = out / f"{board}-{case}"
        log = simulate(board, firmware, inputs, run / "in-place-of-the-board")
        rep = judge(new_run(run, board, "simora", everything, DRY_REFS, firmware, log), firmware, halves[board].result())
        got = {r["what"] for r in rep["rows"] if r["verdict"] == "different"}
        n = sum(r["verdict"] == "equal" for r in rep["rows"])
        return f"{board} {case}", got == want, f"{n} equal, different: {', '.join(sorted(got)) or 'none'}"
    jobs = []
    for board in boards:
        if not engine_ready(board):
            print(f"FAIL  {board}: its engine is not set up (scripts/setup.sh engines; . scripts/env.sh)")
            failed.append(board)
            continue
        fw = out / "firmware" / board
        r = BuildPool().build(KIT / "app", kit(board)["env"], fw)
        if not r["ok"]:
            print(f"FAIL  {board}: build: {r['errors'][:3]}")
            failed.append(board)
            continue
        jobs += [(board, case, fw / "firmware.elf") for case in cases]
    with ThreadPoolExecutor(3) as pool, ThreadPoolExecutor(1) as other:
        halves = {b: other.submit(simora_half, b, everything, DRY_REFS, fw, out / f"{b}-simora")
                  for b, fw in {j[0]: j[2] for j in jobs}.items()}
        for label, ok, text in pool.map(one, jobs):
            print(f"{'ok  ' if ok else 'FAIL'}  {label}: {text}")
            if not ok:
                failed.append(label)
    print(f"reports: {out}")
    print("FAIL: " + ", ".join(failed) if failed else "all as they must be (dry run: no board was involved)")
    return 1 if failed else 0


# ------------------------------------------------------------------ wiring and parts lists

def wiring_files(board: str) -> dict:
    from simora import bom
    b = bom.bill(board, kit(board)["parts"])
    return {"WIRING.md": bom.markdown(b, f"Parity kit: {b['board']}"), "BOM.csv": bom.items_csv(b), "wiring.csv": bom.wires_csv(b)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="upload, read the board, compare")
    r.add_argument("board", choices=BOARDS)
    r.add_argument("--fitted", help="the parts on the board, e.g. bmp280,ds18b20 (default: none, the board alone)")
    r.add_argument("--ref", help="what you measured, e.g. temperature_c=22.5+-0.5,distance_cm=50+-0.5")
    r.add_argument("--port")
    r.add_argument("--env", help="another env of parity/app, e.g. blackpill_dfu")
    r.add_argument("--no-upload", action="store_true")
    c = sub.add_parser("compare", help="Simora's half and the report for a kept run")
    c.add_argument("run", type=Path)
    d = sub.add_parser("dry", help="Simora in the place of the board, with twins")
    d.add_argument("boards", nargs="*", metavar="board", help=f"{', '.join(BOARDS)} (default: all)")
    d.add_argument("--out", type=Path, default=KIT / "out" / "dry")
    sub.add_parser("wiring", help="write WIRING.md, BOM.csv and wiring.csv of every board")
    a = ap.parse_args()
    if a.cmd == "run":
        return at_the_board(a)
    if a.cmd == "compare":
        return show(judge(a.run, a.run / "firmware" / "firmware.elf"), a.run)
    if a.cmd == "dry":
        if set(a.boards) - set(BOARDS):
            ap.error(f"boards: {', '.join(BOARDS)}")
        return dry(a.boards or list(BOARDS), a.out)
    for board in BOARDS:
        for name, text in wiring_files(board).items():
            (KIT / board / name).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
