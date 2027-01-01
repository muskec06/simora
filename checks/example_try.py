# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench's first examples on every board they are offered for: python checks/example_try.py [--examples a,b] [--boards a,b] [--no-twins].

Builds each example as the page does, does what its hints say (simora/appexamples.py `try`) and looks for the promised serial line or HTTP answer. Its twin
has the line that uses the input replaced, and must not show the promised line. Needs the engines and Verino (scripts/env.sh). The
dashboards, whose hints need the device's page, are in checks/web_page.py hints."""
import argparse, asyncio, json, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import EXAMPLE_LIST, EXAMPLES  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402
from simora.serve import _handle_client_message  # noqa: E402

TWINS = {   # example -> (the line that uses the input, the same line without it)
    "blink_knob": ("knob.read_raw().value_or(0)", "2048u"),
    "button_lamp": ("const bool low = !button.read();", "const bool low = false;"),
    "two_tasks": ("presses.send(vr::millis());", ""),
    "servo_knob": ("knob.read_raw().value_or(2048)", "2048u"),
    "thermostat": ("const float t = m->temperature_c;", "const float t = 20.5f; (void)m;"),
    "data_logger": ("if (kept[i] > hi) hi = kept[i];", ""),
    "battery_logger": ("kEvery, pins::SHOW, false", "kEvery"),
    "keeps_count": ('cfg.set("count", count);', ""),
    "motion_light": ("mv < 1500", "mv < 100"),
    "http_client": ('strncmp(line, "on", 2) == 0 || ', ""),
    "ota_update": ("  esp_ota_mark_app_valid_cancel_rollback();\n  vr::log::info(\"version %d works and stays\", VERSION);\n", ""),
    "web_server_wifi": ('strncmp(req, "POST /led ", 10)', 'strncmp(req, "POST /lamp ", 11)'),
    "web_server_w5500": ('strncmp(req, "POST /led ", 10)', 'strncmp(req, "POST /lamp ", 11)'),
    "ble_uart": ("if (!len) continue;", "len = 0; continue;"),
    "wifi_mqtt": ('mqtt.subscribe("lamp/set", 1);', ""),
    "w5500_mqtt": ('mqtt.subscribe("lamp/set", 1);', ""),
    "can_node": ("in.id == 0x200", "in.id == 0x201"),
    "modbus_meter": ("v[0] > 2400", "v[0] > 2500"),
}


async def attempt(example: dict, board: str, app: str, pool: BuildPool) -> tuple:
    """(what each hint showed, why the run did not start)."""
    with tempfile.TemporaryDirectory(prefix="simora-try-") as tmp:
        answers = []   # as the page's log writes them (web/page/js/console.js)
        bench = Bench(Path(tmp), pool, lambda m: answers.append(f"HTTP {m['status']} ← {m['path']}: {m['body']}")
                      if m.get("t") == "http" and "kind" in m and m["kind"] not in ("request", "route", "served") else None)
        try:
            r = await bench.build_run(board, {"src/app.cpp": app}, [dict(p) for p in example["parts"]])
            if not r["ok"]:
                return [], str(r.get("errors") or r.get("error") or r)[:300]
            await bench.wait_vt(4.0)   # as the page check: Wi-Fi is up by then
            shown = []
            for h in example["try"]:
                n, k = len(bench.sess.run.uart), len(answers)
                for m in h["do"]:
                    if "wait" in m:
                        await bench.wait_vt(m["wait"] / 1000)
                    elif m["t"] == "offer_update":   # the page builds the changed code; so does this
                        r = await bench.offer_update({"src/app.cpp": app.replace(*m["edit"])}, [dict(p) for p in example["parts"]], interrupt=m["interrupt"])
                        assert r["ok"], r
                    else:
                        _handle_client_message(bench.sess, json.dumps(m))
                until = bench.sess.run.vt + min(30.0, h["see"].get("within", 2.5))
                while bench.sess.run.vt < until and bench.thread.is_alive():
                    await bench.wait_vt(2.5)
                    if "within" in h["see"] and any(re.search(h["see"]["serial"], line) for _, line in bench.sess.run.uart[n:]):
                        break
                shown.append(any(re.search(h["see"]["serial"], line) for _, line in bench.sess.run.uart[n:]) if "serial" in h["see"]
                             else any(h["see"]["event"] in a for a in answers[k:]))
            return shown, bench.sess.error or ""
        finally:
            await bench.stop_session()


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--examples", default=",".join(TWINS))
    ap.add_argument("--boards", default="")
    ap.add_argument("--no-twins", action="store_true")
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    boards, pool, gate, failed = set(filter(None, a.boards.split(","))), BuildPool(), asyncio.Semaphore(a.jobs), []

    async def one(e, board):
        app = (EXAMPLES / e["file"]).read_text()
        async with gate:
            t0 = time.time()
            shown, why = await attempt(e, board, app, pool)
            ok, text = bool(shown) and all(shown) and not why, f"{shown} {why}"
            if ok and not a.no_twins:
                old, new = TWINS[e["id"]]
                assert app.count(old) == 1, f"{e['id']}: the twin's line is gone"
                got, why = await attempt(e, board, app.replace(old, new), pool)
                ok, text = bool(got) and not all(got) and not why, f"twin {got} {why}"
            print(f"{'ok  ' if ok else 'FAIL'} {e['id']} {board} {time.time() - t0:.0f} s{'' if ok else ': ' + text}", flush=True)
            if not ok:
                failed.append((e["id"], board))
    jobs = [one(e, b) for e in EXAMPLE_LIST if e["id"] in a.examples.split(",") for b in e["boards"] if not boards or b in boards]
    await asyncio.gather(*jobs)
    print(f"examples: {len(jobs)} pairs, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
