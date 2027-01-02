# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench page in a headless browser, with builds: python checks/web_page.py [--chrome PATH] [names].

Starts `simora app` on a free port and drives the page as a person would: parts in the editor, Build & run,
then the panel. Each case checks what the panel and the serial console show, and that the page logged no
error. Needs playwright (pip) and a Chrome or Chromium. Cases:

  expander  ESP32-C3, MCP23017 with INT, LED and button on its pins: a press lights the LED and prints PRESS 1
  amux      ESP32-C3, CD74HC4067: 1.5 V on C2 from the slider -> the firmware prints C2 1500
  keypad    ESP32, 4x4 keypad: a held key shows "held 5" in the panel
  lte       BlackPill, Quectel modem (lte-telemetry): the LTE box shows; "No coverage" logs the user's change and
            the modem's pdpdeact, back to home the app is online again, "Drop connections" is logged
  first     a new visitor on a warmed server (`simora warm`): Build & run of the untouched starter project shows a running
            board within 10 s, and the build line says that nothing had to be compiled; before it the stage shows the board and
            its parts, after it the display, the LED strip and the first slider, without scrolling (1440 and 1280 px wide)
  hints     every starter template and every example on one board each: "Do it" of each hint, and the promised effect shows
  journey   a new user's first minutes in one go: open, Build & run, "Do it", change a line, run again, save; the editor colours the code,
            and the page asks no other host for anything
  save      a changed example is saved, another browser opens the file and has the same board, code, web files and parts; a wrong file
            is refused in words; the examples are grouped with a sentence each, the boards by family
  update_c3, update_s3    the update example: version 2 offered with the power cut, the server stopping and a damaged byte, each once; the event
                          log says after each which version runs; twin: a version that never marks itself valid, the old one comes back
  early_c3, early_f411    an app reads an SHT40 without waiting: it works and a line in Events tells it; with Timing on strict the sensor
                          refuses, in the same session; the driver that waits is told nothing
  signal_c3, signal_f411  a pot's pin follows a tone, then a recording from a file: the firmware prints the lowest and highest value that the
            formula and the file give; a tone outside the range is refused in the event log; the slider ends the signal
  inputs_c3, inputs_f411  a sensor's value and a tone on a pot's pin are saved with the project; another browser opens it, runs it and gets the
            same readings; so does its scenario from the command line, and the twin with another temperature fails;
            an app that takes SCL for a lamp gets the chip setup note in the event log
  battery_c3, battery_l476  the example that sleeps between measurements: the Battery tab's average is under half of what the chip takes awake (its
            data sheet), the life follows from the capacity; twin: it waits awake, the average is at least that current and the tab says why
  supply_c3, supply_f411  the supply goes down with the slider: the board stops and the event log says why; the button sets it back and the app starts
            again; what it stands at is saved with the project, also in its scenario; twin: the small dip that no detector minds stops nothing
  memory_c3, memory_f411  a task with a stack of 4096 bytes: the line under the build names what is left, no note; twin: 2048 bytes, a note and a red number,
            exactly 2048 bytes less left
  cover_c3, cover_f411  before the button is pressed the line under the build names alarm() and its lines have the mark "never"; after it none has,
            and with exact lines (-O0) every line with code is known; twin: alarm() needs a second press, so it stays "never"
  usability ESP32-C3, greenhouse-mux: no run buttons before a run, a compiler error opens its line, the sliders
            stand at what the firmware reads, nothing cut off / faint / unnamed (web_audit.js) at 1920 to 1024 px,
            a reload and an example keep the code; a build tells its step, notes are no alarms, no evaluation is
            chosen beforehand, pin labels are readable, the wiring drawing fits, Space holds a button
"""
import argparse, asyncio, json, os, re, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EVALS = ROOT / "simora" / "evals"
ALONE = ["--no-sandbox", "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"]   # every case runs with all other hosts blocked
CASES = {
    "expander": {"task": "expander-int", "bit": "io gpa pin 5", "press": "key", "panel": ["lamp LED · io.GPA0 on"], "serial": "PRESS 1"},
    "amux": {"task": "amux-scan", "amux": [["mux", "c2", 150]], "panel": ["C2 1.50 V"], "serial": "C2 1[45]\\d\\d"},
    "keypad": {"task": "keypad-keys", "key": "pad:5", "held": "held 5"},
    "lte": {"task": "lte-telemetry", "visible": ["#modemBox"],
            "do": [["serial", "online"], ["wait", 3000], ["click", '[data-dock="net"]'], ["select", "#modemNet", "none"], ["click", "#modemSet"], ["wait", 3000],
                   ["select", "#modemNet", "home"], ["click", "#modemSet"], ["wait", 8000],
                   ["click", "#modemDrop"], ["wait", 2000]],
            "events": ["LTE you → network none", 'LTE modem → +QIURC: "pdpdeact",1', "LTE you → network home",
                        "LTE you → drop the open connections"],
            "serial_count": ["online", 2]},
    "lora": {"task": "lora-sensor", "do": [["fill", "input.sent", "lamp on"], ["click", ".cardctl:has(input.sent) button"], ["wait", 3000]],
             "events": ["LoRa → device lamp on", "LoRa device → ok"], "serial": "RSSI -80", "panel": ["lamp LED"]},
    "phone": {"task": "setup-by-phone", "visible": ["#bleBox", "#mqttBox"],
              "do": [["click", '[data-dock="net"]'], ["click", "#bleConnect"], ["wait", 2000], ["fill", "#bleLine", "wifi simora simora-pass"], ["click", "#bleSend"], ["wait", 6000]],
              "events": ["BLE connected", "BLE you → write: wifi simora", "BLE notify: online 10.0.2.", "device/uptime"], "panel": ["online LED"]},
    "update_c3": {"board": "esp32c3"}, "update_s3": {"board": "esp32s3"},
    "signal_c3": {"board": "esp32c3"}, "signal_f411": {"board": "blackpill"}, "early_c3": {"board": "esp32c3"}, "early_f411": {"board": "blackpill"},
    "battery_c3": {"board": "esp32c3", "chip": "esp32c3"}, "battery_l476": {"board": "nucleo_l476rg", "chip": "stm32l476"},
    "memory_c3": {"board": "esp32c3"}, "memory_f411": {"board": "blackpill"},
    "cover_c3": {"board": "esp32c3"}, "cover_f411": {"board": "blackpill"},
    "supply_c3": {"board": "esp32c3", "low": 2.2}, "supply_f411": {"board": "blackpill", "low": 1.5},
    "inputs_c3": {"board": "esp32c3"}, "inputs_f411": {"board": "blackpill"},
    "first": {}, "hints": {}, "save": {}, "journey": {}, "wires": {},
    "usability": {"task": "greenhouse-mux"},
}


async def build_log(pg) -> str:
    """The start of the build messages; not with QUIET_BUILD set (a public CI log: they can quote Verino's code)."""
    return "(build messages left out)" if os.environ.get("QUIET_BUILD") else (await pg.inner_text("#buildlog"))[:200]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def usability(pw, chrome, port, name, case) -> list:
    task = yaml.safe_load((EVALS / f"{case['task']}.yaml").read_text())
    ref, problems, errs = task["reference"], [], []
    audit = (ROOT / "checks" / "web_audit.js").read_text()
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)

    def want(ok, text):
        if not ok:
            problems.append(text)
    try:
        pg = await b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        want(await pg.is_disabled("#play") and await pg.is_disabled("#stop"), "pause or stop is enabled before a run")
        if not await pg.evaluate("bench.catalog.assistant"):
            want(await pg.is_disabled("#askBtn"), "Send is enabled without a model")

        async def load(app):
            await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(task['board'])}, false);
                setCode({json.dumps(app)}); bench.parts = {json.dumps(ref['parts'])}; renderPartsEdit(); wireSoon(); }}""")
        await load(ref["app"].replace("VR_APP() {", "VR_APP() {\n  int x = undefined_name;", 1))
        line = ref["app"].splitlines().index(next(x for x in ref["app"].splitlines() if x.startswith("VR_APP()"))) + 2
        await pg.evaluate("""() => { window.told = []; new MutationObserver(() => told.push(document.querySelector('#buildlog').innerText))
            .observe(document.querySelector('#buildlog'), { childList: true, subtree: true, characterData: true }); }""")
        await pg.click("#buildRun")
        await pg.wait_for_function("document.querySelector('#buildlog .bad')", timeout=900000)
        told = " | ".join(await pg.evaluate("told"))
        want(re.search(r"compiling · \d+ files · \d+ s", told), f"the build does not tell its step: {told[:200]}")
        if await pg.locator("#buildlog [data-at]").count():
            await pg.locator("#buildlog [data-at]").first.click(); await pg.wait_for_timeout(300)
            at = await pg.evaluate("bench.cm.getCursor().line + 1")
            want(at == line, f"the error opens line {at}, not {line}")
            want(await pg.locator(".CodeMirror .errline").count(), "the error's line is not marked")
        else:
            problems.append("the compiler error is no link to its line")
        await load(ref["app"])
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && /IN [\\d.]+ OUT/.test(document.querySelector('#console').innerText)", timeout=900000)
        want(not await pg.is_disabled("#stop"), "stop is disabled during a run")
        reads = float(re.search(r"IN ([\d.]+) OUT", await pg.inner_text("#console")).group(1))
        shows = await pg.evaluate("""() => { const s = document.querySelector('[data-part="inside"][data-input="temperature_c"]');
            return [+s.value, s.parentElement.querySelector('[data-v]').textContent]; }""")
        want(abs(shows[0] - reads) < 0.1 and shows[1] == f"{reads:g}", f"the firmware reads {reads}, the slider shows {shows}")
        hold = pg.locator('[data-gpbtn="manual"]')
        await hold.focus(); await pg.keyboard.down("Space"); await pg.wait_for_timeout(300)
        held = await pg.inner_text("#gpv-manual")
        await pg.keyboard.up("Space"); await pg.wait_for_timeout(300)
        want((held, await pg.inner_text("#gpv-manual")) == ("pressed", "released"), f"Space does not hold a button ({held})")
        await pg.click("#power")   # off and on: the app starts again and the page goes on
        await pg.wait_for_function("S.events.some(e => e.t === 'power')", timeout=60000)
        at = await pg.evaluate("S.uart.length")
        await pg.wait_for_function(f"S.uart.slice({at}).some(u => /IN [\\d.]+ OUT/.test(u.line))", timeout=120000)
        await pg.click("#stressGo")
        await pg.wait_for_selector("#stressBox .trial", timeout=900000)
        told = await pg.inner_text("#stressBox")
        want(all(x in told for x in ("Inside unplugged", "Inside missing at power-up", "Power cut 3")) and "did not finish" not in told, f"Try failures says: {told[:200]}")
        want(not await pg.is_disabled("#stressGo"), "Try failures stays disabled")
        problems += [f"failures shown: {p}" for p in await pg.evaluate(audit)]
        await pg.click("#stressClose")
        alarm = await pg.evaluate("""() => { const d = document.createElement('i'); d.style.color = 'var(--warn)'; document.body.append(d);
            const warn = getComputedStyle(d).color; d.remove(); return [...document.querySelectorAll('.wn')].filter(e => getComputedStyle(e).color === warn).length; }""")
        want(not alarm, f"{alarm} wiring notes look like errors")
        for w, h in ((1920, 1080), (1500, 950), (1280, 800), (1024, 768)):
            await pg.set_viewport_size({"width": w, "height": h}); await pg.wait_for_timeout(400)
            if w < 1180:   # one column: it takes the whole width
                want(await pg.evaluate("document.querySelector('.p-stage').getBoundingClientRect().right > innerWidth - 30"), f"{w} px: the bench leaves the right side empty")
            for side in (True, False):
                await pg.evaluate(f"openDrawer({json.dumps(side)})"); await pg.wait_for_timeout(200)
                problems += [f"{w} px{'' if side else ', panel closed'}: {p}" for p in await pg.evaluate(audit)]
            small = await pg.evaluate("""() => { const s = document.querySelector('#board'), k = s.getScreenCTM().a;
                return Math.min(...[...s.querySelectorAll('text')].map(t => k * parseFloat(getComputedStyle(t).fontSize))); }""")
            want(small >= 9, f"{w} px: board labels are {small:.1f} px high")
            await pg.evaluate("openDrawer(true)"); await pg.evaluate("document.querySelector('[data-v=\"wiring\"]').click()"); await pg.wait_for_timeout(200)
            fits = await pg.evaluate("""() => { const a = document.querySelector('#wiringView svg').getBoundingClientRect(), b = document.querySelector('.stage').getBoundingClientRect();
                return a.bottom <= b.bottom + 1 && a.right <= b.right + 1; }""")
            want(fits, f"{w} px: the wiring drawing does not fit its panel")
            if os.environ.get("SHOTS"):
                await pg.screenshot(path=f"{os.environ['SHOTS']}/{w}-wiring.png")
            await pg.evaluate("document.querySelector('[data-v=\"board\"]').click()")
            if os.environ.get("SHOTS"):
                await pg.evaluate("openDrawer(true)"); await pg.wait_for_timeout(200)
                await pg.screenshot(path=f"{os.environ['SHOTS']}/{w}.png")
        await pg.set_viewport_size({"width": 900, "height": 768}); await pg.wait_for_timeout(200)
        want(await pg.locator(".narrow").count() and await pg.is_visible(".narrow"), "900 px: no word that the window is too narrow")
        await pg.set_viewport_size({"width": 1500, "height": 950})
        await pg.evaluate("""() => { showEval(true); evalState({ models: [{ id: 'm', label: 'M', price: [1, 2], set: 'affordable' }],
            tasks: [{ id: 'a', title: 'A', board: 'esp32' }, { id: 'b', title: 'B', board: 'esp32' }] }); }""")
        want(not await pg.locator("#evTasks input:checked").count() and await pg.is_disabled("#evRun"), "evaluation tasks are chosen beforehand")
        await pg.evaluate("document.querySelectorAll('#evTasks input').forEach(i => { if (!i.checked) i.click(); })")
        want("2 evaluations" in await pg.inner_text("#evRun") and "$3" in await pg.inner_text("#evRun"), "the button does not say what it starts")
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/evals.png")
        await pg.evaluate("showTab('code')")
        mine = ref["app"] + "\n// mine\n"
        await pg.evaluate(f"bench.cm.setValue({json.dumps(mine)})")
        await pg.reload()
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        want(await pg.evaluate("code()") == mine, "a reload loses the code")
        want(await pg.evaluate("bench.parts.length") == len(ref["parts"]), "a reload loses the parts")
        await pg.evaluate("showTab('code')")
        await pg.click("#examplesBtn")
        await pg.click('.excard[data-ex="button_lamp"]')
        if await pg.locator("#undoProject").count():
            await pg.click("#undoProject")
        want(await pg.evaluate("code()") == mine, "an example takes the code away for good")
        problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


async def wires(pw, chrome, port, name, case) -> list:
    """A part's "Wires": "Holds bus" on an STM32 board, twice (vr::I2c frees the line each time), and no such button on an ESP32 board; "Holds clock" on both: the app tells of it and reads on after "OK"."""
    problems, errs = [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        for board, buttons in (("esp32", 2), ("blackpill", 2)):
            await pg.evaluate(f"selectBoard({json.dumps(board)}, true)")
            await pg.click("#buildRun")
            await pg.wait_for_function(f"S.hello?.board === 'workbench-{board}' && S.uart.length > 3", timeout=900000)
            held = pg.locator('[data-fault="stuck"]')
            if await held.count() != buttons:
                problems.append(f"{board}: {await held.count()} buttons \"Holds bus\", not {buttons}")
            for _ in range(buttons):
                at = await pg.evaluate("S.uart.length")
                await held.first.click()
                try:
                    freed = "S.uart.length > {at} + 6" if board == "esp32" else "S.uart.slice({at}).some(u => /the bus was stuck, freed/.test(u.line))"   # ESP-IDF says nothing of it
                    await pg.wait_for_function(freed.replace("{at}", str(at)), timeout=60000)
                except Exception:
                    problems.append(f"{board}: the held bus shows nothing: {await pg.evaluate('S.uart.slice(-3).map(u => u.line)')}")
                await pg.wait_for_timeout(1500)
            trouble = "/rror|fail|not answer|timeout|missing/i.test(u.line)"
            for fault, want in (("stretching", trouble), ("none", f"!{trouble} && S.uart.length > {{at}} + 6")):
                at = await pg.evaluate("S.uart.length")
                await pg.locator(f'[data-fault="{fault}"]').first.click()
                try:
                    await pg.wait_for_function(f"S.uart.slice({at}).some(u => {want.format(at=at)})", timeout=60000)
                except Exception:
                    problems.append(f"{board}: {fault} shows nothing: {await pg.evaluate('S.uart.slice(-3).map(u => u.line)')}")
            over = await pg.evaluate("""() => [...document.querySelectorAll(".faultrow")].filter(r => r.scrollWidth > r.clientWidth + 1 || r.querySelector(".seg").getBoundingClientRect().right > r.parentElement.getBoundingClientRect().right).length""")
            if over:
                problems.append(f"{board}: the buttons of {over} parts are wider than their card")
            if os.environ.get("SHOTS"):
                await pg.screenshot(path=f"{os.environ['SHOTS']}/wires-{board}.png")
            await pg.click("#stop")
            await pg.wait_for_function("S.end", timeout=30000)
    except Exception as e:
        problems.append(f"{type(e).__name__}: {str(e)[:300]}")
    finally:
        await b.close()
    return problems + errs


async def first(pw, chrome, port, name, case) -> list:
    problems, errs = [], []
    await asyncio.to_thread(subprocess.run, [sys.executable, "-m", "simora", "warm"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        inside = """(want) => { const box = document.querySelector('.stage').getBoundingClientRect();
            return want.filter(w => { const e = [...document.querySelectorAll('.stage ' + w[0])].find(e => e.checkVisibility() && (!w[1] || e.textContent.includes(w[1])));
                const r = e?.getBoundingClientRect(); return !r || !r.width || r.top < box.top - 1 || r.bottom > box.bottom + 1 || r.right > box.right + 1; }).map(w => w.join(' ')); }"""
        sizes = ((1280, 800), (1440, 900), (1920, 1080))

        async def in_view(when, want):
            for w, h in sizes:
                await pg.set_viewport_size({"width": w, "height": h}); await pg.wait_for_timeout(500)
                problems.extend(f"{when}, {w} px: {x} is out of view" for x in await pg.evaluate(inside, want))
                if os.environ.get("SHOTS"):
                    await pg.screenshot(path=f"{os.environ['SHOTS']}/first-{when.split()[0]}-{w}.png")
        await pg.wait_for_timeout(1000)
        label = await pg.evaluate("bench.board.label")
        await in_view("before a run", [["#board text", label], ["#board text", "boot"], [".plan", "env"], [".plan", "oled"]])
        t0 = time.time()
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && parseFloat(document.querySelector('#clock').textContent) > 0", timeout=300000)
        took = time.time() - t0
        print(f"     first run on the board after {took:.1f} s")
        if took > 10:
            problems.append(f"the first run took {took:.1f} s on a warmed server")
        if "nothing to compile" not in await pg.inner_text("#buildlog"):
            problems.append(f"the starter project was compiled: {await build_log(pg)}")
        await pg.wait_for_timeout(3000)
        await in_view("running", [["canvas.oled"], [".strip"], ['[data-input="temperature_c"]'], ["#board text", label]])
        problems += [f"running: {p}" for p in await pg.evaluate((ROOT / "checks" / "web_audit.js").read_text())]
        problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


async def journey(pw, chrome, port, name, case) -> list:
    problems, asked = [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    try:
        pg = await (await b.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)).new_page()
        pg.on("pageerror", lambda e: problems.append(f"page error: {e}"))
        pg.on("request", lambda r: asked.append(r.url) if not r.url.startswith((f"http://127.0.0.1:{port}", f"ws://127.0.0.1:{port}", "data:", "blob:")) else None)
        t0 = time.time()
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        if not await pg.locator(".CodeMirror .cm-keyword").count():
            problems.append("the editor does not colour the code")
        await pg.click("#buildRun")
        await pg.wait_for_function("S.uart.some(m => /T 23/.test(m.line))", timeout=600000)
        ran = time.time() - t0
        await pg.click("#tryDo")
        await pg.wait_for_function("/Done/.test(document.querySelector('#tryText b')?.textContent)", timeout=30000)
        await pg.evaluate("bench.cm.setValue(code().replace('CLIMATE NODE', 'MY FIRST RUN').replace('\"T %', '\"mine: T %'))")
        t1 = time.time()
        await pg.keyboard.press("Control+Enter")
        await pg.wait_for_function("S.uart.some(m => /mine: T /.test(m.line))", timeout=600000)
        print(f"     first run after {ran:.0f} s, a changed line runs after {time.time() - t1:.0f} s", flush=True)
        if "ended" in await pg.inner_text("#foot"):
            problems.append("the foot still tells of the run before")
        async with pg.expect_download() as dl:
            await pg.click("#saveProject")
        from simora.projectzip import unpack
        if "MY FIRST RUN" not in unpack(Path(await (await dl.value).path()).read_bytes())["files"]["src/app.cpp"]:
            problems.append("the saved project lacks the change")
        if asked:
            problems.append(f"asked other hosts: {sorted(set(asked))[:4]}")
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/journey.png")
    finally:
        await b.close()
    return problems


async def save(pw, chrome, port, name, case) -> list:
    problems, errs = [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)

    async def visitor():
        pg = await (await b.new_context(viewport={"width": 1280, "height": 860}, accept_downloads=True)).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        return pg

    def want(ok, text):
        if not ok:
            problems.append(text)
    try:
        with tempfile.TemporaryDirectory(prefix="simora-save-") as tmp:
            pg = await visitor()
            groups = await pg.evaluate("[...document.querySelectorAll('#boardSel optgroup')].map(g => g.children.length)")
            want(len(groups) >= 4 and sum(groups) == await pg.evaluate("bench.catalog.boards.length"), f"boards are not grouped: {groups}")
            await pg.click("#examplesBtn")
            cards = await pg.evaluate("[...document.querySelectorAll('.excard')].map(c => [c.dataset.ex, c.querySelector('span').textContent])")
            want(len(cards) == 1 + await pg.evaluate("bench.catalog.examples.length") and all(len(t) > 20 for _, t in cards), f"examples without a sentence: {cards}")
            if os.environ.get("SHOTS"):
                await pg.screenshot(path=f"{os.environ['SHOTS']}/examples.png")
            await pg.click('.excard[data-ex="dashboard_esp"]')
            await pg.evaluate("bench.cm.setValue(code() + '\\n// mine: ü °C\\n')")
            before = await pg.evaluate("project()")
            async with pg.expect_download() as dl:
                await pg.click("#saveProject")
            path = Path(tmp) / (await dl.value).suggested_filename
            await (await dl.value).save_as(path)
            want(path.suffix == ".zip" and "web/" in " ".join(before["files"]), f"saved as {path.name} with {list(before['files'])}")
            other = await visitor()
            want(await other.evaluate("project()") != before, "the second browser already has the project")
            await other.set_input_files("#projectFile", str(path))
            await other.wait_for_function("code().includes('// mine')", timeout=10000)
            want(await other.evaluate("project()") == before, "the opened project is not the saved one")
            await other.reload()
            await other.wait_for_function("bench.catalog !== null", timeout=30000)
            want(await other.evaluate("project()") == before, "a reload loses the opened project")
            wrong = Path(tmp) / "holiday.zip"
            wrong.write_bytes(b"not a zip")
            await other.set_input_files("#projectFile", str(wrong))
            await other.wait_for_function("document.querySelector('#buildlog').textContent.includes('no zip file')", timeout=10000)
            want(await other.evaluate("project()") == before, "a wrong file changed the project")
            problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


async def hints(pw, chrome, port, name, case) -> list:
    """Three pages at a time; HINTS=<words> keeps the projects whose name has one of them."""
    from simora.appboards import BOARDS, EXAMPLE_LIST
    jobs, seen = [], set()
    for b, spec in BOARDS.items():
        if (tpl := spec.get("template", b)) not in seen:
            seen.add(tpl); jobs.append((b, None))
    jobs += [(e["boards"][0], e["id"]) for e in EXAMPLE_LIST]
    words = os.environ.get("HINTS", "").split()
    jobs = [j for j in jobs if not words or any(w in f"{j[0]} {j[1] or 'starter'}" for w in words)]
    if not jobs:
        return [f"no project has one of the words {words} in its name"]
    problems, gate = [], asyncio.Semaphore(3)   # under the server's 4 sessions: one may still be closing
    br = await pw.chromium.launch(executable_path=chrome, args=ALONE)

    async def one(board, ex):
        what = f"{board} {ex or 'starter'}"
        async with gate:
            pg = await (await br.new_context(viewport={"width": 1440, "height": 900})).new_page()
            pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
            try:
                await pg.goto(f"http://127.0.0.1:{port}/")
                await pg.wait_for_function("bench.catalog !== null", timeout=30000)
                await pg.select_option("#boardSel", board)
                if ex:
                    await pg.evaluate(f"loadExample({json.dumps(ex)})")
                await pg.wait_for_function("bench.wiring?.board === bench.board.id", timeout=20000)
                await pg.click("#buildRun")
                await pg.wait_for_function("S.vt > 4 || S.end || document.querySelector('#buildlog .bad')", timeout=900000)
                if why := await pg.evaluate("S.end?.error"):   # the engine's own words
                    raise RuntimeError(why)
                n = await pg.evaluate("hintsOf(code()).length")
                if not n:
                    problems.append(f"{what}: nothing to try")
                for k in range(n):
                    await pg.evaluate(f"showTry('run', {k})")
                    see = await pg.evaluate(f"hintsOf(code())[{k}].see")
                    await pg.click("#tryDo")
                    await pg.wait_for_function("/Done|No answer/.test(document.querySelector('#tryText b').textContent)", timeout=120000)   # the page gives up in virtual time; a busy runner needs longer
                    ok = "Done" in await pg.inner_text("#tryText b")
                    if "page" in see:
                        for _ in range(40):
                            text = await pg.frames[-1].inner_text("body")
                            if ok := bool(re.search(see["page"], text)):
                                break
                            await pg.wait_for_timeout(250)
                        else:
                            problems.append(f"{what}: the device's page shows {text[:200]!r}")
                    if not ok:
                        problems.append(f"{what}, hint {k + 1}: {see} not seen by {await pg.evaluate('S.vt'):.1f} s (lag {await pg.evaluate('S.lag'):.1f} s); serial: {(await pg.inner_text('#console'))[-160:]!r}; "
                                        f"events: {(await pg.inner_text('#events'))[-160:]!r}")
                    if os.environ.get("SHOTS"):
                        await pg.screenshot(path=f"{os.environ['SHOTS']}/hint-{board}-{ex}-{k}.png")
                print(f"     {what}: {n} hint{'s' if n != 1 else ''}", flush=True)
            except Exception as e:   # noqa: BLE001 - the other projects still count
                problems.append(f"{what}: {str(e)[:200]}; the server said {await pg.evaluate('S.end?.error')!r}; {await build_log(pg)}")
            finally:
                await pg.context.close()
    try:
        await asyncio.gather(*(one(*j) for j in jobs))
    finally:
        await br.close()
    return problems


SPAN_APP = """#include <verino.h>
#include "pins.h"
namespace { vr::AnalogIn knob{pins::KNOB}; }
VR_APP() {
  for (;;) {
    int lo = 9999, hi = 0;
    for (int i = 0; i < 500; ++i) {
      const int mv = int(knob.read_mv().value_or(0));
      if (mv < lo) lo = mv;
      if (mv > hi) hi = mv;
      vr::delay_ms(2);
    }
    vr::log::info("LOW %d HIGH %d", lo, hi);
  }
}
"""
TONE, RECORDING = {"amp": 0.8, "hz": 5, "offset": 1.2, "noise": 0}, [0.5] * 20 + [1.5] * 10   # volts; 5 and 100 / 30 Hz: whole waves in the app's second
SPAN_MV = 66   # docs/pins.md: how near the ADC inputs come


EARLY_APP = """#include <verino.h>
#include <sht4x.h>
#include "pins.h"
namespace {
vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Sht4x right{i2c, pins::RH_ADDR};
}
VR_APP() {
  vr::begin(right);
  for (;;) {
    if (const auto r = right.read()) vr::log::info("RIGHT %.1f", r->temperature_c);
    else vr::log::info("RIGHT none");
#ifdef EARLY
    const uint8_t cmd[] = {0xFD};
    uint8_t got[6] = {};
    i2c.write(pins::RH_ADDR, cmd, 1);
    if (i2c.read(pins::RH_ADDR, got, 6) == vr::Err::Ok) vr::log::info("EARLY %.1f", -45.0 + 175.0 * (got[0] << 8 | got[1]) / 65535.0);
    else vr::log::info("EARLY none");
#endif
    vr::delay_ms(300);
  }
}
"""


async def early(pw, chrome, port, name, case) -> list:
    problems, errs = [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)

        async def last(word, skip=2):   # the value that the app prints after `word` from now on
            lines = f"S.uart.filter(u => u.line.includes('{word} '))"
            n = await pg.evaluate(f"{lines}.length")
            await pg.wait_for_function(f"{lines}.length > {n + skip}", timeout=60000)
            return (await pg.evaluate(f"{lines}.at(-1).line")).split(word)[1].strip()
        told = "S.events.filter(e => e.t === 'note' && /too early/.test(e.text)).map(e => e.text)"
        for app in ("#define EARLY\n" + EARLY_APP, EARLY_APP):
            await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(case['board'])}, false);
                setCode({json.dumps(app)}); bench.parts = [{{name: "rh", model: "sht4x", address: 0x44}}]; renderPartsEdit(); wireSoon(); }}""")
            await pg.evaluate("() => { if (S.hello) S.before = true; }")   # the page starts a new S with the next session
            await pg.click("#buildRun")
            await pg.wait_for_function("!S.before && S.hello && S.uart.some(u => /RIGHT /.test(u.line)) || /error:/.test(document.body.innerText)", timeout=600000)
            if await pg.evaluate("S.before || !S.hello"):
                return [*problems, "the app does not build: " + (await pg.evaluate("document.body.innerText")).split("error:")[1][:200]]
            right = await last("RIGHT")
            if not right[:1].isdigit():
                problems.append(f"the driver that waits reads {right}")
            notes = await pg.evaluate(told)
            if "EARLY" not in app.split("\n")[0]:
                if notes:
                    problems.append(f"told although the driver waits: {notes}")
                continue
            if (got := await last("EARLY")) != right:
                problems.append(f"warn: the early read gives {got}, the right one {right}")
            if len(notes) != 1 or "rh was read" not in notes[0]:
                problems.append(f"warn: expected one line about rh, got {notes}")
            if os.environ.get("SHOT"):
                await pg.screenshot(path=os.environ["SHOT"])
            await pg.select_option("#timing", "strict")
            if (got := await last("EARLY")) != "none" or (await last("RIGHT")) != right:
                problems.append(f"strict: the early read gives {got}")
            await pg.select_option("#timing", "warn")
            if (got := await last("EARLY")) != right:
                problems.append(f"warn again: the early read gives {got}")
        problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


async def signal(pw, chrome, port, name, case) -> list:
    problems, errs = [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(case['board'])}, false);
            setCode({json.dumps(SPAN_APP)}); bench.parts = [{{name: "knob", type: "pot"}}]; renderPartsEdit(); wireSoon(); }}""")
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && S.hello.gpio_parts && S.uart.length > 1", timeout=900000)

        async def span(what, lo, hi):   # volts; the second line after the change: the first one may hold both
            lines = "S.uart.filter(u => /LOW /.test(u.line)).length"   # not the boot log, which takes its time on the UART
            n = await pg.evaluate(lines)
            await pg.wait_for_function(f"{lines} > {n + 1}", timeout=120000)
            got = re.search(r"LOW (\d+) HIGH (\d+)", await pg.evaluate("JSON.stringify(S.uart[S.uart.length - 1])"))
            if not got or abs(int(got[1]) - lo * 1000) > SPAN_MV or abs(int(got[2]) - hi * 1000) > SPAN_MV:
                problems.append(f"{what}: expected {lo * 1000:.0f} to {hi * 1000:.0f} mV, got {got and got[0]}")
        await pg.click('[data-follow="knob"]')
        for k, v in TONE.items():
            await pg.fill(f'.followform [data-k="{k}"]', str(v))
        await pg.click(".followform [data-start]")
        await span("tone", TONE["offset"] - TONE["amp"], TONE["offset"] + TONE["amp"])
        if "0.8@5Hz" not in await pg.inner_text("#gpv-knob"):
            problems.append("the part does not show its signal")
        if os.environ.get("SHOT"):
            await pg.screenshot(path=os.environ["SHOT"])
        await pg.fill('.followform [data-k="amp"]', "9")   # twin: refused, the tone before it goes on
        await pg.click(".followform [data-start]")
        await pg.wait_for_function("S.events.some(e => e.t === 'error' && /outside 0/.test(e.error))", timeout=10000)
        await span("tone after a refused one", TONE["offset"] - TONE["amp"], TONE["offset"] + TONE["amp"])
        await pg.set_input_files(".followform [type=file]", {"name": "run.csv", "mimeType": "text/csv", "buffer": "\n".join(map(str, ["volts", *RECORDING])).encode()})
        await pg.fill('.followform [data-k="rate_hz"]', "100")
        await pg.click(".followform [data-start]")
        await span("recording", min(RECORDING), max(RECORDING))
        await pg.click(".followform [data-stop]")
        volts = 3.3 * float(await pg.input_value('[data-gprange="knob"]')) / 100
        await span("slider again", volts, volts)
        problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


INPUTS_APP = SPAN_APP.replace('#include "pins.h"\n', '#include <bme280.h>\n#include "pins.h"\n').replace(
    "vr::AnalogIn knob", "vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}}; Bme280 env{i2c, pins::ENV_ADDR}; vr::AnalogIn knob").replace(
    "VR_APP() {", "VR_APP() {\n  vr::begin(env);", 1).replace('vr::log::info("', 'const auto e = env.read(); vr::log::info("T %.1f ', 1).replace('HIGH %d", ', 'HIGH %d", e ? e->temperature_c : -99.0f, ')
WARM = 31.5   # degrees C; the slider of a BME280 goes from -40 to 85


async def inputs(pw, chrome, port, name, case) -> list:
    """Save, close, open: the same readings (phase 27/02)."""
    import zipfile
    problems, errs = [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    lo, hi = (1000 * (TONE["offset"] + s * TONE["amp"]) for s in (-1, 1))

    async def visitor():
        pg = await (await b.new_context(viewport={"width": 1500, "height": 950}, accept_downloads=True)).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        return pg

    async def runs(pg):
        await pg.evaluate("S = fresh()")   # nothing of the run before counts
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && S.hello.gpio_parts && S.uart.length > 1", timeout=900000)

    async def reads(pg, what):
        lines = "S.uart.map(u => u.line).filter(x => x.includes('HIGH'))"
        n = await pg.evaluate(f"{lines}.length")
        await pg.wait_for_function(f"{lines}.length > {n + 2}", timeout=120000)
        line = await pg.evaluate(f"{lines}.pop()")
        got = re.search(r"T (-?[\d.]+) LOW (\d+) HIGH (\d+)", line)
        if not got or abs(float(got[1]) - WARM) > 0.11 or abs(int(got[2]) - lo) > SPAN_MV or abs(int(got[3]) - hi) > SPAN_MV:
            problems.append(f"{what}: {line!r} for {WARM} C and {lo:.0f} to {hi:.0f} mV")
    try:
        with tempfile.TemporaryDirectory(prefix="simora-inputs-") as tmp:
            pg = await visitor()
            await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(case['board'])}, false); setCode({json.dumps(INPUTS_APP)});
                bench.parts = [{{name: "env", model: "bme280", address: 118}}, {{name: "knob", type: "pot"}}]; renderPartsEdit(); wireSoon(); }}""")
            await runs(pg)
            await pg.evaluate(f"""() => {{ const s = document.querySelector('input.slider[data-part=env][data-input=temperature_c]'); s.value = {WARM}; s.dispatchEvent(new Event('change')); }}""")
            await pg.click('[data-follow="knob"]')
            for k, v in TONE.items():
                await pg.fill(f'.followform [data-k="{k}"]', str(v))
            await pg.click(".followform [data-start]")
            await reads(pg, "before")
            async with pg.expect_download() as dl:
                await pg.click("#saveProject")
            path = Path(tmp) / "project.zip"
            await (await dl.value).save_as(path)
            await pg.context.close()
            other = await visitor()
            await other.set_input_files("#projectFile", str(path))
            await other.wait_for_function("code().includes('HIGH')", timeout=10000)
            await runs(other)
            await reads(other, "opened again")
            if "∿" not in await other.inner_text("#gpv-knob"):
                problems.append("the opened project's knob does not show its signal")
            shown = await other.input_value("input.slider[data-part=env][data-input=temperature_c]")
            if abs(float(shown) - WARM) > 0.11:
                problems.append(f"the slider stands at {shown}")
            await runs(other)   # and it runs again with them
            await reads(other, "second run")
            if notes := await other.evaluate("S.events.filter(e => e.t === 'note').map(e => e.text)"):
                problems.append(f"notes on a sound app: {notes}")
            await other.evaluate(f"setCode({json.dumps(INPUTS_APP.replace('vr::begin(env);', 'vr::begin(env); static vr::Pin thief{pins::I2C_SCL, vr::Output}; (void)thief.begin();'))})")
            await runs(other)
            await other.wait_for_function("S.events.some(e => e.t === 'note' && /chip setup: \\w+: no pin carries SCL/.test(e.text))", timeout=60000)
            await other.context.close()
            zipfile.ZipFile(path).extractall(Path(tmp) / "p")
            problems += await asyncio.to_thread(from_the_command_line, Path(tmp) / "p")
            problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


def from_the_command_line(project: Path) -> list:
    """The saved project built without the page; its scenario says the temperature that was set, the twin with another one does not."""
    r = subprocess.run(["pio", "run", "-d", str(project)], capture_output=True, text=True, errors="replace")
    if r.returncode:
        return ["the saved project does not build: " + " ".join(x for x in r.stderr.splitlines() if "error" in x)[:300]]
    f = project / "sim" / "scenario.yaml"
    spec = yaml.safe_load(f.read_text())
    spec["steps"].append({"expect": {"uart": rf"T {re.escape(f'{WARM:.1f}')} LOW", "within": "5s"}})
    out = []
    for twin in (False, True):
        if twin:
            spec["board"]["parts"][0]["set"]["temperature_c"] = WARM - 10
        f.write_text(yaml.safe_dump(spec, sort_keys=False))
        r = subprocess.run([sys.executable, "-m", "simora", "run", str(f)], capture_output=True, text=True, cwd=ROOT)
        if (f'"result": "{"fail" if twin else "pass"}"') not in r.stdout:
            out.append(f"the {'twin' if twin else 'scenario'}: {(r.stdout + r.stderr)[-400:]}")
    return out


async def update(pw, chrome, port, name, case) -> list:
    problems, errs = [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)

    async def one(how):   # each in its own session: the board starts with version 1
        pg = await (await b.new_context(viewport={"width": 1500, "height": 950})).new_page()
        pg.on("pageerror", lambda e: errs.append(f"{how}: {e}"))
        try:
            await pg.goto(f"http://127.0.0.1:{port}/")
            await pg.wait_for_function("bench.catalog !== null", timeout=30000)
            await pg.select_option("#boardSel", case["board"])
            await pg.evaluate("loadExample('ota_update')")
            await pg.wait_for_function("bench.wiring?.board === bench.board.id", timeout=20000)
            await pg.click("#buildRun")
            await pg.wait_for_function("S.vt > 1 || document.querySelector('#buildlog .bad')", timeout=900000)
            await pg.evaluate("""(bad) => { showDock('net'); const a = code().replace('VERSION = 1', 'VERSION = 2');
                setCode(bad ? a.replace('      keep_this_version();', '      esp_restart();') : a); }""", how == "bad")
            if how != "bad":
                await pg.select_option("#updateHow", how)
            await pg.click("#updateGo")
            last = "went back to it" if how == "bad" else "version 2 marked itself valid"
            await pg.wait_for_function(f"document.querySelector('#events').textContent.includes({json.dumps(last)})", timeout=300000)
            log = [x for x in (await pg.inner_text("#events")).split("\n") if "Update:" in x]
            want = {"power": ["power off in the middle", "version 1 runs from factory", "version 2 runs from ota_0"], "server": ["the server stopped", "no restart, version 1 goes on", "version 2 runs"],
                    "damaged": ["one byte changed", "no restart, version 1 goes on", "version 2 runs"], "bad": ["version 2 runs from ota_0, not marked valid yet", "version 1 runs from factory: the bootloader went back"]}[how]
            rest = iter(log[1:])   # after the offer, in this order
            if missing := [w for w in want if not any(w in x for x in rest)]:
                problems.append(f"{how}: {missing} not in this order in {log}")
            now = await pg.inner_text("#updateNow")
            if now != ("version 1 runs" if how == "bad" else "version 2 runs"):
                problems.append(f"{how}: beside the button: {now!r}")
            if os.environ.get("SHOT") and how == "power":
                await pg.screenshot(path=os.environ["SHOT"])
        except Exception as e:   # noqa: BLE001 - the other ways still count
            problems.append(f"{how}: {str(e)[:200]}; {await build_log(pg)}; {(await pg.inner_text('#events'))[-300:]}")
        finally:
            await pg.context.close()
    try:
        for pair in (("power", "bad"), ("server", "damaged")):   # two at a time
            await asyncio.gather(*(one(h) for h in pair))
        problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


SUPPLY_APP = """// Supply check
#include <verino.h>
VR_APP() {
  vr::log::info("START");
  for (unsigned n = 1;; ++n) { vr::log::info("ALIVE %u", n); vr::delay_ms(200); }
}
"""


async def supply(pw, chrome, port, name, case) -> list:
    import zipfile
    problems = []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    starts, alive = ("S.uart.filter(u => u.line.includes('%s')).length" % w for w in ("START", "ALIVE"))

    async def move(pg, volts):
        """The slider; what the app says in the second after it: (starts, lines)"""
        await pg.evaluate(f"""() => {{ const s = $("supply"); s.value = {volts}; s.dispatchEvent(new Event("input")); s.dispatchEvent(new Event("change")); }}""")
        await pg.wait_for_function(f"S.supply === {volts}", timeout=20000)
        t, n, k = await pg.evaluate("S.vt"), await pg.evaluate(starts), await pg.evaluate(alive)
        await pg.wait_for_function(f"S.vt > {t} + 1", timeout=120000)
        return await pg.evaluate(starts) - n, await pg.evaluate(alive) - k
    try:
        with tempfile.TemporaryDirectory(prefix="simora-supply-") as tmp:
            pg = await (await b.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)).new_page()
            pg.on("pageerror", lambda e: problems.append(f"page error: {e}"))
            await pg.goto(f"http://127.0.0.1:{port}/")
            await pg.wait_for_function("bench.catalog !== null", timeout=30000)
            if await pg.is_visible("#supplyBox"):
                problems.append("the control shows before a board runs")
            await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(case['board'])}, false); setCode({json.dumps(SUPPLY_APP)}); bench.parts = []; renderPartsEdit(); wireSoon(); }}""")
            await pg.click("#buildRun")
            await pg.wait_for_function(f"{alive} > 3 || document.querySelector('#buildlog .bad')", timeout=900000)
            dip, low = await move(pg, 3.0), await move(pg, case["low"])
            if os.environ.get("SHOTS"):
                await pg.screenshot(path=f"{os.environ['SHOTS']}/{name}.png")
            shown = await pg.inner_text("#supplyBack")
            n = await pg.evaluate(starts)
            await pg.click("#supplyBack")
            await pg.wait_for_function(f"{starts} > {n}", timeout=60000)
            await pg.wait_for_function(f"{alive} > 0 && S.uart.at(-1).line.includes('ALIVE')", timeout=60000)
            log = await pg.text_content("#events")
            print(f"     {name}: 3.0 V {dip}, {case['low']} V {low} (starts, lines in a second)", flush=True)
            if dip[0] or dip[1] < 4 or low[1] > 1:
                problems.append(f"(starts, lines) at 3.0 V {dip}, at {case['low']} V {low}")
            if shown != f"{case['low']:.2f} V" or not all(f"supply {v:g} V" in log for v in (3.0, case["low"], 3.3)):
                problems.append(f"shown {shown}; the event log: {log[-300:]!r}")
            wide = await pg.evaluate("""() => { const h = $("supplyBox").parentElement; return [h.scrollWidth, h.clientWidth]; }""")
            if wide[0] > wide[1]:
                problems.append(f"the line over the board is {wide[0]} px in {wide[1]}")
            await move(pg, 2.9)
            async with pg.expect_download() as dl:
                await pg.click("#saveProject")
            path = Path(tmp) / "project.zip"
            await (await dl.value).save_as(path)
            if "- supply: 2.9" not in zipfile.ZipFile(path).read("sim/scenario.yaml").decode():
                problems.append("the saved scenario does not set the supply")
            other = await (await b.new_context(viewport={"width": 1280, "height": 900})).new_page()
            await other.goto(f"http://127.0.0.1:{port}/")
            await other.wait_for_function("bench.catalog !== null", timeout=30000)
            await other.set_input_files("#projectFile", str(path))
            await other.wait_for_function("code().includes('Supply check')", timeout=10000)
            await other.click("#buildRun")
            await other.wait_for_function(f"{alive} > 1", timeout=900000)
            if await other.inner_text("#supplyBack") != "2.90 V":
                problems.append("the opened project's supply is " + await other.inner_text("#supplyBack"))
    finally:
        await b.close()
    return problems


async def battery(pw, chrome, port, name, case) -> list:
    from simora.battery import currents
    idle, problems, asleep = currents(case["chip"])["idle"], [], "vr::sleep::light(kEvery, pins::SHOW, false)"
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)

    async def look(twin):
        what = "twin" if twin else "example"
        pg = await (await b.new_context(viewport={"width": 1440, "height": 900})).new_page()
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        await pg.select_option("#boardSel", case["board"])
        await pg.evaluate("loadExample('battery_logger')")
        await pg.wait_for_function("bench.wiring?.board === bench.board.id && code().includes('Runs on a battery')", timeout=20000)
        if twin:
            if not await pg.evaluate(f"code().includes({json.dumps(asleep)})"):
                problems.append("the twin's line is gone")
            await pg.evaluate(f"setCode(code().replace({json.dumps(asleep)}, 'vr::delay_ms(kEvery)'))")
        await pg.click("#buildRun")
        await pg.wait_for_function("S.vt > 1 || document.querySelector('#buildlog .bad')", timeout=900000)
        await pg.click('[data-dock="battery"]')
        await pg.fill("#batMah", "500")
        await pg.wait_for_function("S.battery && S.battery.vt - S.battery.from_s > 9.5", timeout=120000)   # two rounds of 5 s
        got = await pg.evaluate("""() => { paintBattery(); return { ma: S.battery.average_ma, mean: $("batMean").innerText, life: $("batLife").innerText,
            tip: $("batTip").innerText, shares: $("batShares").innerText.replace(/\\s+/g, " "), note: $("batNote").innerText, shown: !!$("batBox").offsetParent } }""")
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/{name}-{what}.png")
        print(f"     {name} {what}: {got['mean']}, {got['life']}: {got['shares'][:120]}", flush=True)
        hours = 500 / got["ma"]
        life = float(got["life"].split()[0]) * {"hours": 1, "days": 24, "years": 24 * 365.25}[got["life"].split()[1]]
        if not got["shown"] or abs(life / hours - 1) > 0.06 or "Estimated from data sheets" not in got["note"]:
            problems.append(f"{what}: {got}")
        if not twin and (got["ma"] > idle / 2 or got["tip"] or "light sleep" not in got["shares"]):
            problems.append(f"example: {got}, awake it takes {idle} mA")
        if twin and (got["ma"] < 0.95 * idle or "vr::sleep::light" not in got["tip"]):
            problems.append(f"twin: {got}, awake it takes {idle} mA")
        await pg.click("#batAgain")   # the average starts again
        await pg.wait_for_function("S.battery.from_s > 9.5", timeout=60000)
    try:
        await asyncio.gather(look(False), look(True))
    finally:
        await b.close()
    return problems


MEMORY_APP = """// Memory check
#include <verino.h>
#include <verino_rtos.h>
namespace {
volatile int sum;
[[gnu::noinline]] void work() {
  volatile uint8_t room[1800];
  for (unsigned i = 0; i < sizeof room; ++i) room[i] = uint8_t(i);
  sum = room[7];
}
vr::Task<4096> worker{"worker", 1, [] { for (;;) { work(); vr::delay_ms(100); } }};
}  // namespace
VR_APP() {
  worker.start();
  for (;;) { vr::log::info("ROUND"); vr::delay_ms(500); }
}
"""


async def memory(pw, chrome, port, name, case) -> list:
    problems = []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)

    async def look(twin):
        what = "twin" if twin else "app"
        pg = await (await b.new_context(viewport={"width": 1440, "height": 900})).new_page()
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(case['board'])}, false);
            setCode({json.dumps(MEMORY_APP.replace("Task<4096>", "Task<2048>") if twin else MEMORY_APP)}); bench.parts = []; renderPartsEdit(); wireSoon(); }}""")
        await pg.click("#buildRun")
        await pg.wait_for_function("S.vt > 5 || document.querySelector('#buildlog .bad')", timeout=900000)
        got = await pg.evaluate("""() => ({ line: $("memLine")?.innerText || "", low: !!document.querySelector("#memLine .low"), notes: S.events.filter(e => e.t === "note").map(e => e.text),
            left: S.memory?.stacks.find(s => s.stack === "worker")?.left })""")
        if os.environ.get("SHOTS"):
            await pg.evaluate("openDrawer(true)")
            await pg.wait_for_timeout(500)
            await pg.screenshot(path=f"{os.environ['SHOTS']}/{name}-{what}.png")
        print(f"     {name} {what}: {got['line']}", flush=True)
        said = [n for n in got["notes"] if "the stack of worker is nearly full" in n]
        if f"worker {got['left']}" not in got["line"] or got["low"] != twin or len(said) != twin or not (got["left"] < 256) == twin:
            problems.append(f"{what}: {got}")
        return got["left"]
    try:
        roomy, small = await asyncio.gather(look(False), look(True))
        if roomy is not None and small is not None and roomy - small != 2048:   # the same work, 2048 bytes less
            problems.append(f"{roomy} bytes left of 4096, {small} of 2048")
    finally:
        await b.close()
    return problems


COVER_APP = """#include <verino.h>
#include "pins.h"
namespace {
vr::Pin key{pins::KEY, vr::InputPullup};
int pressed = 0;
int beats = 0;

[[gnu::noinline]] void alarm(int n) {   // never
  vr::log::warn("ALARM %d", n);         // never
  beats = 0;                            // never
}                                       // never
}  // namespace
VR_APP() {
  bool was = false;
  for (;;) {
    const bool low = !key.read();
    if (low && !was) {
      ++pressed;                        // never
      if (pressed == 1) alarm(beats);   // never
    }
    was = low;
    if (++beats % 50 == 0) vr::log::info("BEAT");
    vr::delay_ms(20);
  }
}
"""


async def cover(pw, chrome, port, name, case) -> list:
    problems = []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    marks = """() => { const d = bench.docs["src/app.cpp"], out = { ran: [], never: [], text: $("covLine")?.innerText || "", lag: S.lag, vt: S.vt, exact: S.coverage?.lines_exact, unsure: S.coverage?.lines["src/app.cpp"]?.unsure };
        d.eachLine(l => { for (const k of ["ran", "never"]) if ((l.gutterClass || "").includes("cov-" + k)) out[k].push(d.getLineNumber(l) + 1); }); return out; }"""

    async def look(twin):
        what = "twin" if twin else "app"
        app = COVER_APP.replace("pressed == 1", "pressed == 2") if twin else COVER_APP
        rare = [n for n, line in enumerate(app.splitlines(), 1) if "// never" in line]
        inside = rare[:4]   # alarm()
        pg = await (await b.new_context(viewport={"width": 1440, "height": 900})).new_page()
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(case['board'])}, false);
            setCode({json.dumps(app)}); bench.parts = [{{name: 'key', type: 'button'}}]; renderPartsEdit(); wireSoon(); }}""")
        for exact in (False, True):
            await pg.click("#covExact" if exact else "#buildRun")
            if exact:
                await pg.wait_for_function("bench.building", timeout=30000)
            await pg.wait_for_function(f"!bench.building && S.coverage && S.vt > 4 && !S.end && S.coverage.lines_exact === {json.dumps(exact)} || document.querySelector('#buildlog .bad')", timeout=900000)
            before = await pg.evaluate(marks)
            if os.environ.get("SHOTS"):
                await pg.screenshot(path=f"{os.environ['SHOTS']}/{name}-{what}-{exact}.png")
            await pg.evaluate("send({t: 'part', name: 'key', value: 1})")
            await pg.wait_for_function(f"S.vt > {before['vt']} + 1", timeout=60000)
            await pg.evaluate("send({t: 'part', name: 'key', value: 0})")
            await pg.wait_for_function(f"S.vt > {before['vt']} + 3", timeout=60000)
            after = await pg.evaluate(marks)
            print(f"     {name} {what} {'exact' if exact else 'release'}: {before['text']} -> {after['text']} (lag {after['lag']} s, not known {len(after['unsure'] or [])})", flush=True)
            if "Never ran: alarm" not in before["text"] or not set(before["never"]) & set(inside) or set(before["ran"]) & set(rare):
                problems.append(f"{what}, exact {exact}, before the button: {before}")
            if twin != ("Never ran: alarm" in after["text"]) or twin != bool(set(after["never"]) & set(inside)) or twin == bool(set(after["ran"]) & set(inside)):
                problems.append(f"{what}, exact {exact}, after the button: {after}")
            if exact and (before["never"] != rare or after["never"] != (inside if twin else []) or after["unsure"]):
                problems.append(f"{what}: exact lines {before} then {after}, marked in the source {rare}")
    try:
        await asyncio.gather(look(False), look(True))
    finally:
        await b.close()
    return problems


async def run_case(pw, chrome, port, name, case) -> list:
    task = yaml.safe_load((EVALS / f"{case['task']}.yaml").read_text())
    ref, problems, errs = task["reference"], [], []
    b = await pw.chromium.launch(executable_path=chrome, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null", timeout=30000)
        await pg.evaluate(f"""() => {{ showTab('code'); selectBoard({json.dumps(task['board'])}, false);
            setCode({json.dumps(ref['app'])}); bench.parts = {json.dumps(ref['parts'])}; renderPartsEdit(); wireSoon(); }}""")
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && S.hello.gpio_parts", timeout=900000)
        await pg.wait_for_timeout(2500)
        panel = lambda: pg.evaluate("() => [...document.querySelectorAll('.gp')].map(e => e.innerText.replace(/\\s+/g, ' ')).join(' | ')")
        if case.get("bit"):   # an expander's pins as switches: one click turns the level at that pin over
            sw = pg.locator(f'[aria-label="{case["bit"]}"]')
            was = await sw.get_attribute("aria-pressed")
            await sw.click()
            await pg.wait_for_timeout(2000)
            if await sw.get_attribute("aria-pressed") == was:
                problems.append(f"{case['bit']}: the switch stays {was}")
        if case.get("press"):
            btn = pg.locator(f'[data-gpbtn="{case["press"]}"]')
            await btn.dispatch_event("pointerdown"); await pg.wait_for_timeout(400); await btn.dispatch_event("pointerup")
            await pg.wait_for_timeout(1500)
        for part, ch, val in case.get("amux", []):
            await pg.select_option(f'[data-gpamch="{part}"]', ch)
            await pg.fill(f'[data-gpamv="{part}"]', str(val))
            await pg.dispatch_event(f'[data-gpamv="{part}"]', "input")
            await pg.wait_for_timeout(2500)
        for sel in case.get("visible", []):
            if await pg.locator(sel).evaluate("e => e.classList.contains('hidden')"):
                problems.append(f"{sel} is hidden")
        for step in case.get("do", []):
            if step[0] == "select":
                await pg.select_option(step[1], step[2])
            elif step[0] == "click":
                await pg.click(step[1])
            elif step[0] == "fill":
                await pg.fill(step[1], step[2])
                if os.environ.get("SHOT"):
                    await pg.screenshot(path=os.environ["SHOT"])
            elif step[0] == "wait":
                await pg.wait_for_timeout(step[1])
            elif step[0] == "serial":   # until the firmware has printed this
                await pg.wait_for_function(f"document.querySelector('#console').innerText.includes({json.dumps(step[1])})",
                                           timeout=60000)
        if case.get("key"):
            k = pg.locator(f'[data-gpkey="{case["key"]}"]')
            await k.dispatch_event("pointerdown")
            for _ in range(50):   # the simulation runs behind on a loaded machine
                if case["held"] in (text := await panel()):
                    break
                await pg.wait_for_timeout(200)
            else:
                problems.append(f"panel while held lacks {case['held']!r}: {text[-200:]}")
            await k.dispatch_event("pointerup")
        text = await panel()
        problems += [f"panel lacks {want!r}: {text[-200:]}" for want in case.get("panel", []) if want not in text]
        serial = await pg.inner_text("#console")
        if case.get("serial") and not re.search(case["serial"], serial):
            problems.append(f"serial lacks /{case['serial']}/: {serial[-200:]}")
        events = await pg.inner_text("#events")
        problems += [f"event log lacks {want!r}: {events[-300:]}" for want in case.get("events", []) if want not in events]
        if case.get("serial_count"):
            word, n = case["serial_count"]
            if len(re.findall(rf"\b{word}\b", serial)) < n:
                problems.append(f"serial has {word!r} fewer than {n} times: {serial[-300:]}")
        problems += [f"page error: {e}" for e in errs]
    finally:
        await b.close()
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium") or "")
    ap.add_argument("names", nargs="*", default=list(CASES))
    a = ap.parse_args(argv)
    from playwright.async_api import async_playwright
    port = free_port()
    app = subprocess.Popen([sys.executable, "-m", "simora", "app", "--no-warm", "--port", str(port)], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                           env=dict(os.environ, PYTHONPATH=str(ROOT)))
    failed = 0
    try:
        time.sleep(3)

        async def all_cases():
            async with async_playwright() as pw:
                out = {}
                for n in a.names:
                    out[n] = await {"usability": usability, "first": first, "hints": hints, "save": save, "journey": journey, "wires": wires, "inputs_c3": inputs, "inputs_f411": inputs, "supply_c3": supply, "supply_f411": supply, "battery_c3": battery, "battery_l476": battery, "memory_c3": memory, "memory_f411": memory, "cover_c3": cover, "cover_f411": cover, "update_c3": update, "update_s3": update, "signal_c3": signal, "signal_f411": signal, "early_c3": early, "early_f411": early}.get(n, run_case)(pw, a.chrome, port, n, CASES[n])
                return out
        for n, problems in asyncio.run(all_cases()).items():
            print(("ok   " if not problems else "FAIL ") + n + "".join("\n     " + p for p in problems))
            failed += bool(problems)
    finally:
        app.terminate()
        err = app.communicate(timeout=10)[1]
        if "Traceback" in err:
            print("server traceback:\n" + err[-2000:]); failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
