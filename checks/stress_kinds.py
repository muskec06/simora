# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""`simora stress` against six kinds of app (spikes/stress): the good one passes, each bad one is caught for what it does.
Then the three apps of spikes/flash-save, about what a device keeps: the good one, one that loses it at a power cut, one that wears its flash out.

    python3 checks/stress_kinds.py [--boards blackpill,esp32c3,esp32c6,nrf52840]     # the firmware must be built (scripts/scenarios.sh stress)
    python3 checks/stress_kinds.py --flash     # only the apps of spikes/flash-save
"""
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.stress import stress, text  # noqa: E402

KINDS = {0: (), 1: ("crash", "hang"), 2: ("hang",), 3: ("silent",), 4: ("lost",), 5: ()}   # app -> what "room unplugged" may be called
WARNS = ("blackpill", "nrf52840")   # app 5 waits for the end of the power there: it hangs after a sag that only warns

FLASH = {"nucleo_g071rb": "g071", "esp32c3": "esp32c3"}   # env -> scenario
KEEPS = {"": set(), "_1": {"lost"}, "_2": {"wear"}}       # build -> what stress must call it


def flash_kinds() -> int:
    bad, here = 0, ROOT / "spikes/flash-save"
    for env, board in FLASH.items():
        for app, want in KEEPS.items():
            body = (here / f"sim/scenario-{board}.yaml").read_text().replace(f"../.pio/build/{env}/", f"{here}/.pio/build/{env}{app}/")
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / f"{board}.yaml"
                f.write_text(body)
                res = stress(f, Path(d) / "out")
            seen = {x["kind"] for x in res.get("findings", [])}
            ok = res["result"] == ("fail" if want else "pass") and seen == want
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {env} keeps{app or ' well'}: {res['result']} {', '.join(sorted(seen)) or '-'}", flush=True)
            if not ok:
                print(text(res))
    print(f"stress kinds of flash: {len(FLASH) * len(KEEPS)} runs, {bad} wrong")
    return bad


def main() -> int:
    if "--flash" in sys.argv:
        return int(bool(flash_kinds()))
    boards = sys.argv[sys.argv.index("--boards") + 1].split(",") if "--boards" in sys.argv else ["blackpill", "esp32c3", "esp32c6", "nrf52840"]
    bad = 0
    for board in boards:
        src = ROOT / f"spikes/stress/sim/scenario-{board}.yaml"
        for mode, want in KINDS.items():
            if mode == 5 and board not in WARNS:
                continue
            bits, levels = iter(range(3)), re.search(r"- drive: \{(.*)\}", src.read_text())[1]
            driven = re.sub(r": 0", lambda m: f": {mode >> next(bits) & 1}", levels)
            body = src.read_text().replace(levels, driven).replace("APP 0", f"APP {mode}").replace("../.pio", str(src.parents[1] / ".pio"))
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / f"{board}.yaml"
                f.write_text(body)
                res = stress(f, Path(d) / "out")
            seen = {x["kind"] for x in res.get("findings", []) if x["what"].startswith("room unplugged")}
            others = [x for x in res.get("findings", []) if not x["what"].startswith("room")]
            sags = [x for x in others if x["what"].startswith("supply") and x["kind"] == "hang"]
            if mode == 5 and len(sags) == 1:
                others, seen = [x for x in others if x not in sags], {"hang"} if others == sags else {"?"}
                want = ("hang",)
            ok = res["result"] != "error" and (mode < 5 or bool(want)) and (seen <= set(want) and bool(seen) == bool(want)) and not others and (mode or res["result"] == "pass")
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {board} app {mode}: {res['result']} {', '.join(sorted(seen)) or '-'}", flush=True)
            if not ok:
                print(text(res))
    print(f"stress kinds: {len(boards) * (len(KINDS) - 1) + sum(b in WARNS for b in boards)} runs, {bad} wrong")
    return int(bool(bad) or "--boards" not in sys.argv and bool(flash_kinds()))


if __name__ == "__main__":
    sys.exit(main())
