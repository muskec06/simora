# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench page loads and its parts editor offers the S3-10 controls (headless Chrome, no build).
The build-and-run cases are in checks/web_page.py. Skipped without playwright or Chrome."""
import asyncio, json, os, shutil, socket, subprocess, sys, time
from pathlib import Path

import pytest

pw_api = pytest.importorskip("playwright.async_api")
CHROME = shutil.which("google-chrome") or shutil.which("chromium")
pytestmark = pytest.mark.skipif(not CHROME, reason="no Chrome")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, "-m", "simora", "app", "--no-warm", "--port", str(port)], cwd=ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                         env=dict(os.environ, PYTHONPATH=str(ROOT), SIMORA_POOL="0"))
    time.sleep(2.5)
    yield port
    p.terminate()
    assert "Traceback" not in p.communicate(timeout=10)[1]


def page(port, parts, js):
    async def go():
        async with pw_api.async_playwright() as pw:
            b = await pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
            pg = await b.new_page(viewport={"width": 1400, "height": 900})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(f"http://127.0.0.1:{port}/")
            await pg.wait_for_function("bench.catalog !== null", timeout=20000)
            await pg.evaluate(f"() => {{ showTab('code'); selectBoard('esp32c3', false); bench.parts = {json.dumps(parts)}; renderPartsEdit(); }}")
            out = await pg.evaluate(js)
            await b.close()
            return out, errs
    return asyncio.run(go())


def test_editor_offers_expander_pins_int_and_mux(app_port):
    parts = [{"name": "io", "model": "mcp23017", "address": 32}, {"name": "mux", "model": "tca9548a", "address": 112},
             {"name": "env", "model": "sht3x", "address": 68}, {"name": "lamp", "type": "led"}]
    out, errs = page(app_port, parts, """() => ({
        pins: [...document.querySelectorAll('#partsEdit select[data-k=pin] option')].map(o => o.value),
        int: document.querySelectorAll('#partsEdit input[data-k=int]').length,
        mux: [...document.querySelectorAll('#partsEdit select[data-k=mux] option')].map(o => o.value) })""")
    assert not errs
    assert "io.GPA0" in out["pins"] and "io.GPB7" in out["pins"]
    assert out["int"] == 1                                  # the MCP23017 only (not the TCA9548A, not the SHT3x)
    assert "mux.3" in out["mux"] and "" in out["mux"]       # the SHT3x may go behind the switch


def test_twin_no_expander_no_expander_pins(app_port):
    out, errs = page(app_port, [{"name": "lamp", "type": "led"}],
                     "() => document.querySelectorAll('#partsEdit optgroup[label=\"I/O expander pins\"]').length")
    assert not errs and out == 0
