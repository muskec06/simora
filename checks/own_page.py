# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench on a project of the user's own (`simora app --project`), in a headless browser: python checks/own_page.py [--chrome PATH] [--jobs 2] [env ...]
The project is spikes/own in a folder of its own: a button that turns an LED over, without Verino, by ESP-IDF or Arduino, on QEMU and esp-emulator; for Renode a sketch of the same kind on a Blue Pill (SKETCH).
A person adds a button and an LED on the page, runs, presses: the firmware prints PRESSED 1 and the LED lights. Twin: the LED hangs on another pin, so it stays dark.
A sensor project (SENSORS: spikes/own-arduino, whose I2C pins or unit are not the workbench's): the person adds a BME280 and types no pin; Adafruit's library reads what the card says.
Twin: the module has the other address, so the library does not find it.
Then "Try failures" ends with a result, the memory line and, where the engine tells it, the coverage line show; a reload keeps the parts; no source file has changed."""
import argparse
import asyncio
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))
from web_page import ALONE, free_port   # noqa: E402

PINS = {"bluepill": ("PB12", "PB13", "PA1")}   # button, LED, the twin's LED
SENSORS = {"esp32c6": "GPIO4", "nucleo_l476rg": "PB7", "nrf52840_dk": "P0.26", "esp32s3": "GPIO8"}   # its SDA
ENVS = ("arduino_esp32c3", "idf_esp32c6", "bluepill", "esp32c6", "nucleo_l476rg")
INI = "[env:bluepill]\nplatform = ststm32\nboard = bluepill_f103c8\nframework = arduino\n"
SKETCH = """#include <Arduino.h>
unsigned long last; int n, presses, was = HIGH;
void setup() { Serial.begin(115200); pinMode(PB12, INPUT_PULLUP); pinMode(PB13, OUTPUT); Serial.println("START 1"); last = millis(); }
void loop() {
  if (millis() - last >= 500) { last += 500; Serial.print("TICK "); Serial.println(++n); }
  int now = digitalRead(PB12);
  if (was == HIGH && now == LOW) { digitalWrite(PB13, ++presses & 1); Serial.print("PRESSED "); Serial.println(presses); }
  was = now; delay(10);
}
"""


def sources(project: Path) -> dict:
    return {str(f.relative_to(project)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(project.rglob("*"))
            if f.is_file() and ".pio" not in f.parts and not f.name.startswith("sdkconfig.")}   # PlatformIO's own ESP-IDF build writes sdkconfig.<env>


async def visit(pw, chrome: str, port: int, env: str, twin: bool) -> list:
    problems, what = [], "twin" if twin else "app"
    button, led, other = PINS.get(env, ("GPIO4", "GPIO5", "GPIO7"))
    b = await pw.chromium.launch(executable_path=chrome or None, args=ALONE)

    def want(ok, text):
        if not ok:
            problems.append(f"{what}: {text}")
    try:
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        for hidden in ("#editor", "#examplesBtn", "#boardSel", "#railChat", "#saveProject"):
            want(not await pg.is_visible(hidden), f"{hidden} shows")
        for i, (kind, name, pin) in enumerate((("t:button", "key", button), ("t:led", "lamp", other if twin else led))):
            await pg.click("#addPart")
            await pg.fill(f'[data-i="{i}"][data-k="name"]', name)
            await pg.keyboard.press("Tab")
            await pg.select_option(f'[data-i="{i}"][data-k="kind"]', kind)
            await pg.select_option(f'[data-i="{i}"][data-k="pin"]', pin)
        await pg.click("#buildRun")
        await pg.wait_for_function("(S.hello && /TICK \\d/.test(document.querySelector('#console').innerText)) || document.querySelector('#buildlog .bad')", timeout=240000)
        if bad := await pg.evaluate("document.querySelector('#buildlog .bad') ? document.querySelector('#buildlog').innerText.slice(0, 600) : ''"):
            return [*problems, f"{what}: no run: {bad}"]
        await pg.wait_for_function("S.vt > 1", timeout=60000)
        key = pg.locator('[data-gpbtn="key"]')
        await key.dispatch_event("pointerdown")
        await pg.wait_for_function("S.vt > 2", timeout=60000)
        await key.dispatch_event("pointerup")
        await pg.wait_for_function("S.vt > 6", timeout=90000)
        serial = await pg.inner_text("#console")
        lamp = await pg.evaluate("[...document.querySelectorAll('.gp')].map(e => e.innerText.replace(/\\s+/g, ' ')).find(t => /lamp/.test(t)) || ''")
        want(bool(re.search(r"PRESSED 1\b", serial)), f"serial: {serial[-160:]!r}")
        want(bool(re.search(r"\bon\b", lamp)) != twin, f"the LED's card: {lamp!r}")
        log = await pg.inner_text("#buildlog")
        want("Ready in" in log and (re.search(r"\d+ bytes", log) or "does not show the chip's memory" in log), f"no memory line: {log!r}")
        want(bool(re.search(r"functions? ran", log)) == ("esp32c6" not in env), f"coverage line: {log!r}")
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/own-{env}-{what}.png")
        want("ran over" not in log + await pg.inner_text("#events"), "a stack of this small sketch is said to run over")
        if not twin:
            await pg.click("#stressGo")
            await pg.wait_for_function("!document.querySelector('#stressBox').classList.contains('hidden') && !document.querySelector('#stressGo').disabled", timeout=240000)
            print(f"     {env}: {log.splitlines()[-1][:150]} | {(await pg.inner_text('#stressBox'))[:120]!r}", flush=True)
        await pg.reload()
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        want(await pg.evaluate("bench.parts.map(p => p.name).join()") == "key,lamp", "a reload loses the parts")
    finally:
        await b.close()
    return problems


async def sensor(pw, chrome: str, port: int, env: str, twin: bool) -> list:
    problems, what = [], "twin" if twin else "app"
    b = await pw.chromium.launch(executable_path=chrome or None, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        about = await pg.inner_text(".ownbox")
        if f"SDA {SENSORS[env]}" not in about:
            problems.append(f"{what}: the page does not name the bus: {about!r}")
        await pg.click("#addPart")
        await pg.fill('[data-i="0"][data-k="name"]', "air")
        await pg.keyboard.press("Tab")
        await pg.select_option('[data-i="0"][data-k="kind"]', "m:generic_bme280")
        if twin:
            await pg.select_option('[data-i="0"][data-k="address"]', "119")
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && /BME280 LIB/.test(document.querySelector('#console').innerText) || document.querySelector('#buildlog .bad')", timeout=240000)
        if bad := await pg.evaluate("document.querySelector('#buildlog .bad') ? document.querySelector('#buildlog').innerText.slice(0, 600) : ''"):
            return [*problems, f"{what}: no run: {bad}"]
        line = await pg.evaluate("document.querySelector('#console').innerText.match(/BME280 LIB.*/)[0]")
        part = await pg.evaluate("S.hello.parts.find(p => p.name === 'air')")
        told = await pg.evaluate("Object.fromEntries([...document.querySelectorAll('[data-part=\"air\"][data-input], [data-dev=\"air\"][data-input]')].map(e => [e.dataset.input, e.value]))")
        read = [float(v) for v in re.findall(r"-?[0-9.]+", line.partition("LIB")[2])]
        print(f"     {env} {what}: {line!r}, bus {part.get('bus')}, card {told}", flush=True)
        want = [float(told[k]) / scale for k, scale in (("temperature_c", 1), ("humidity_pct", 1), ("pressure_pa", 100))]
        if (len(read) == 3 and all(abs(r - w) <= 1 for r, w in zip(read, want, strict=True))) == twin:   # the sketch prints no decimals of the last two
            problems.append(f"{what}: {line!r}")
        if os.environ.get("SHOTS"):
            await pg.click("[data-tab=wiring]") if await pg.query_selector("[data-tab=wiring]") else None
            await pg.screenshot(path=f"{os.environ['SHOTS']}/own-{env}-{what}.png")
    finally:
        await b.close()
    return problems


async def one(pw, chrome: str, env: str, first: asyncio.Lock) -> list:
    with tempfile.TemporaryDirectory(prefix="simora-own-") as t:
        project = Path(t) / "customer"
        if env == "bluepill":
            (project / "src").mkdir(parents=True)
            (project / "platformio.ini").write_text(INI)
            (project / "src" / "main.cpp").write_text(SKETCH)
        else:
            spike = ROOT / "spikes" / ("own-arduino" if env in SENSORS else "own")
            shutil.copytree(spike, project, ignore=shutil.ignore_patterns(".pio", "sim", "gen.py", "sdkconfig.idf*", ".simora"))
            built = spike / ".pio" / "build" / env   # a build that is there already is taken along; on Actions there is none
            if env in SENSORS and (built / "firmware.elf").exists():
                shutil.copytree(built, project / ".pio" / "build" / env, ignore=shutil.ignore_patterns("*.a", "lib*", "Framework*"))
                (project / ".pio" / "build" / env / "firmware.elf").touch()
        was, port = sources(project), free_port()
        await first.acquire()   # one start, with its build, at a time: on a new computer two would install the same tools at once
        app = await asyncio.create_subprocess_exec(sys.executable, "-m", "simora", "app", "--project", str(project), "-e", env, "--port", str(port), cwd=ROOT,
                                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, PYTHONPATH=str(ROOT)))
        try:
            try:
                while line := (await asyncio.wait_for(app.stdout.readline(), 900)).decode():
                    if "open http" in line:
                        break
            finally:
                first.release()
            if not line:
                return [f"no server: {(await app.stderr.read()).decode()[-600:]}"]
            problems = [p for r in [await (sensor if env in SENSORS else visit)(pw, chrome, port, env, twin) for twin in (False, True)] for p in r]
        finally:
            if app.returncode is None:
                app.terminate()
        err = (await app.communicate())[1].decode()
        if "Traceback" in err:
            problems.append("server traceback: " + err[-1500:])
        if sources(project) != was:
            problems.append(f"files of the project changed: {sorted(set(sources(project).items()) ^ set(was.items()))[:4]}")
        return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium") or "")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("envs", nargs="*", default=list(ENVS))
    a = ap.parse_args()
    from playwright.async_api import async_playwright

    async def every():
        gate, first = asyncio.Semaphore(a.jobs), asyncio.Lock()

        async def held(pw, env):
            async with gate:
                return env, await one(pw, a.chrome, env, first)
        async with async_playwright() as pw:
            return await asyncio.gather(*(held(pw, e) for e in a.envs))
    results = asyncio.run(every())
    for env, problems in results:
        print(("ok   " if not problems else "FAIL ") + env + "".join("\n     " + p for p in problems))
    print(f"own page: {sum(not p for _, p in results)} of {len(results)} projects")
    return 1 if any(p for _, p in results) else 0


if __name__ == "__main__":
    sys.exit(main())
