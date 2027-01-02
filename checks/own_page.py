# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench on a project of the user's own (`simora app --project`), in a headless browser: python checks/own_page.py [--chrome PATH] [--jobs 2] [env ...]
The project is spikes/own in a folder of its own: a button that turns an LED over, without Verino, by ESP-IDF or Arduino, on QEMU and esp-emulator; for Renode a sketch of the same kind on a Blue Pill (SKETCH).
A person adds a button and an LED on the page, runs, presses: the firmware prints PRESSED 1 and the LED lights. Twin: the LED hangs on another pin, so it stays dark.
A sensor project (SENSORS: spikes/own-arduino, whose I2C pins or unit are not the workbench's): the person adds a BME280 and types no pin; Adafruit's library reads what the card says.
Twin: the module has the other address, so the library does not find it.
Parts with more than one connection: the W25Q32 of the sensor projects by its chip select, an HC-SR04 at the Blue Pill by trigger and echo; twins: one of the pins is another.
A project whose console is the chip's USB serial unit (USB_SKETCH): the page finds it there, and the lines stop and go on with the cable. Twin: the cable is not pulled.
A project with a radio (WIFI): the person types the network that the firmware looks for and the port that its server uses, and opens the device's page. Twin: nothing typed, so it finds no such network.
The Battery tab: the average of a sketch that waits lies between the data sheet's idle and run current, or the page says why there is none.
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
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "checks"), str(ROOT)]
from web_page import ALONE, free_port   # noqa: E402
from simora.battery import currents   # noqa: E402

PINS = {"bluepill": ("PB12", "PB13", "PA1"), "numaker_m032se": ("PC4", "PC5", "PC3"), "zero": ("PA21", "PA20", "PA15")}   # button, LED, the twin's LED
SONAR = {"bluepill": ("PA4", "PA5", "PA6"), "zero": ("PA6", "PA7", "PA18")}   # HC-SR04: trigger, echo, the twin's echo; STM32duino's pulseIn() cannot do pins 8 to 15 (docs/lessons.md)
FLASH = {"esp32c6": ("GPIO10", "GPIO3"), "esp32s3": ("GPIO10", "GPIO14"), "nucleo_l476rg": ("PA4", "PB0"), "nrf52840_dk": ("P0.22", "P0.28")}   # its chip select, the twin's
SENSORS = {"esp32c6": "GPIO4", "nucleo_l476rg": "PB7", "nrf52840_dk": "P0.26", "esp32s3": "GPIO8"}   # its SDA
ENVS = ("arduino_esp32c3", "idf_esp32c6", "bluepill", "esp32c6", "nucleo_l476rg", "wifi_esp32c6", "numaker_m032se", "zero", "blackpill_f411ce", "usb_esp32c3", "usb_blackpill")
HAND = {"blackpill_f411ce": ("PB4", "PB5"), "esp32c3": ("GPIO6", "GPIO7")}   # spikes/i2c-hand: SDA and SCL, which the firmware drives by hand
POT = {"numaker_m032se": ("PB7", "PB6")}   # A0; the twin's A1: another ADC channel
CHIPS = {"arduino_esp32c3": "esp32c3", "bluepill": "stm32f103", "numaker_m032se": "m032", "zero": "samd21"}   # of simora/battery.py
INI = "[env:bluepill]\nplatform = ststm32@20.1.0\nboard = bluepill_f103c8\nframework = arduino\n"
SKETCH = """#include <Arduino.h>
unsigned long last; int n, presses, was = HIGH;
void setup() { Serial.begin(115200); pinMode(PB12, INPUT_PULLUP); pinMode(PB13, OUTPUT); pinMode(PA4, OUTPUT); pinMode(PA5, INPUT); Serial.println("START 1"); last = millis(); }
void loop() {
  if (millis() - last >= 500) { last += 500; Serial.print("TICK "); Serial.println(++n);
    digitalWrite(PA4, HIGH); delayMicroseconds(10); digitalWrite(PA4, LOW); Serial.print("CM "); Serial.println(pulseIn(PA5, HIGH, 30000) / 58); }
  int now = digitalRead(PB12);
  if (was == HIGH && now == LOW) { digitalWrite(PB13, ++presses & 1); Serial.print("PRESSED "); Serial.println(presses); }
  was = now; delay(10);
}
"""
ZERO_INI = "[env:zero]\nplatform = atmelsam@9.1.0\nboard = zero\nframework = arduino\n"
ZERO = SKETCH.replace("PB12", "7").replace("PB13", "6").replace("PA4", "8").replace("PA5", "9").replace("pulseIn(9, HIGH, 30000)", "echo()")   # D7 PA21, D6 PA20, D8 PA6, D9 PA7
# its own clock in place of pulseIn(), which counts loops and reads a quarter too much here (docs/limits.md)
ZERO = ZERO.replace("void setup()", """unsigned long echo() {
  unsigned long from = micros(), up;
  while (!digitalRead(9)) if (micros() - from > 30000) return 0;
  for (up = micros(); digitalRead(9);) if (micros() - from > 30000) return 0;
  return micros() - up;
}
void setup()""", 1)

NUMAKER_INI = "[env:numaker_m032se]\nplatform = symlink://%s\nboard = numaker_m032se\nframework = stddriver\n" % (ROOT / "simora" / "pio" / "numicro")
NUMAKER = """#include <stdio.h>
#include "NuMicro.h"
static volatile uint32_t ms;
void SysTick_Handler(void) { ms++; }
int main(void) {
  SYS_UnlockReg();
  CLK_EnableModuleClock(UART0_MODULE); CLK_SetModuleClock(UART0_MODULE, CLK_CLKSEL1_UART0SEL_HIRC, CLK_CLKDIV0_UART0(1));
  CLK_EnableModuleClock(ADC_MODULE); CLK_SetModuleClock(ADC_MODULE, CLK_CLKSEL2_ADCSEL_PCLK1, CLK_CLKDIV0_ADC(2));
  SystemCoreClockUpdate();
  SYS->GPB_MFPH = SYS_GPB_MFPH_PB12MFP_UART0_RXD | SYS_GPB_MFPH_PB13MFP_UART0_TXD; SYS->GPB_MFPL = SYS_GPB_MFPL_PB7MFP_ADC0_CH7;
  ADC_POWER_ON(ADC); ADC_Open(ADC, ADC_ADCR_DIFFEN_SINGLE_END, ADC_ADCR_ADMD_SINGLE, BIT7);
  SYS_LockReg();
  UART_Open(UART0, 115200); printf("START 1\\n");
  GPIO_SetMode(PC, BIT4, GPIO_MODE_QUASI); GPIO_SetMode(PC, BIT5, GPIO_MODE_OUTPUT); PC5 = 0;
  SysTick_Config(SystemCoreClock / 1000);
  uint32_t last = 0; int n = 0, presses = 0, was = 1;
  while (1) {
    if (ms - last >= 500) {
      last += 500; printf("TICK %d\\n", ++n);
      ADC_CLR_INT_FLAG(ADC, ADC_ADF_INT); ADC_START_CONV(ADC); while (!ADC_GET_INT_FLAG(ADC, ADC_ADF_INT));
      printf("POT %lu\\n", (unsigned long)ADC_GET_CONVERSION_DATA(ADC, 7));
    }
    int now = PC4;
    if (was && !now) { PC5 = ++presses & 1; printf("PRESSED %d\\n", presses); }
    was = now; __WFI();
  }
}
"""

WIFI_INI = "[env:wifi_esp32c6]\nplatform = espressif32@9.0.0\nboard = esp32-c6-devkitc-1\nframework = arduino\n"
WIFI = """#include <Arduino.h>
#include <WebServer.h>
#include <WiFi.h>
WebServer server(8080);
void setup() {
  Serial.begin(115200); Serial.println("START 1");
  WiFi.begin("workshop", "bench-no-7");
  server.on("/", [] { server.send(200, "text/plain", "hello from the workshop"); });
}
void loop() {
  static bool up;
  if (!up && WiFi.status() == WL_CONNECTED) { up = true; server.begin(); Serial.print("JOINED "); Serial.println(WiFi.SSID()); }
  static int n;
  if (up) server.handleClient();
  if (++n % 100 == 0) { Serial.print("TICK "); Serial.println(n / 100); }
  delay(10);
}
"""

USB_INI = "[env:usb_esp32c3]\nplatform = espressif32@9.0.0\nboard = esp32-c3-devkitm-1\nframework = arduino\nbuild_flags = -DARDUINO_USB_MODE=1 -DARDUINO_USB_CDC_ON_BOOT=1\n"
USB_SKETCH = "#include <Arduino.h>\nint n;\nvoid setup() { Serial.begin(115200); while (!Serial) delay(10); Serial.println(\"START 1\"); }\n" \
             "void loop() { Serial.print(\"TICK \"); Serial.println(++n); delay(200); }\n"
USB_F411 = "[env:usb_blackpill]\nplatform = ststm32@20.1.0\nboard = blackpill_f411ce\nframework = arduino\nbuild_flags = -DPIO_FRAMEWORK_ARDUINO_ENABLE_CDC -DUSBCON\n"
WRITTEN = {"usb_esp32c3": (USB_INI, "main.cpp", USB_SKETCH), "usb_blackpill": (USB_F411, "main.cpp", USB_SKETCH), "bluepill": (INI, "main.cpp", SKETCH), "wifi_esp32c6": (WIFI_INI, "main.cpp", WIFI), "numaker_m032se": (NUMAKER_INI, "main.c", NUMAKER), "zero": (ZERO_INI, "main.cpp", ZERO)}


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
        if env in SONAR:
            await pg.click("#addPart")
            await pg.fill('[data-i="2"][data-k="name"]', "sonar")
            await pg.keyboard.press("Tab")
            await pg.select_option('[data-i="2"][data-k="kind"]', "m:generic_hcsr04")
            for role, pin in (("trig", SONAR[env][0]), ("echo", SONAR[env][2 if twin else 1])):
                await pg.select_option(f'[data-i="2"][data-role="{role}"]', pin)
        if env in POT:
            await pg.click("#addPart")
            await pg.fill('[data-i="2"][data-k="name"]', "knob")
            await pg.keyboard.press("Tab")
            await pg.select_option('[data-i="2"][data-k="kind"]', "t:pot")
            await pg.select_option('[data-i="2"][data-k="pin"]', POT[env][twin])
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
        if env in SONAR:
            told = await pg.evaluate("Object.fromEntries([...document.querySelectorAll('[data-part=\"sonar\"][data-input], [data-dev=\"sonar\"][data-input]')].map(e => [e.dataset.input, e.value]))")
            cm = int(re.findall(r"CM (\d+)", serial)[-1])
            print(f"     {env} {what}: {cm} cm, card {told}", flush=True)
            want((cm > 0 and abs(cm - float(next(iter(told.values()), -9))) <= 1) != twin, f"sonar: {cm} cm, card {told}")
        if env in POT:   # at half, as it starts
            raw = int(re.findall(r"POT (\d+)", serial)[-1])
            print(f"     {env} {what}: the potentiometer reads {raw}", flush=True)
            want((2040 <= raw <= 2056) != twin, f"potentiometer: {raw}")
        await pg.click('[data-dock="battery"]')
        if chip := CHIPS.get(env):
            await pg.wait_for_function("S.battery && S.battery.average_ma", timeout=60000)
            ma, limits = await pg.evaluate("S.battery.shares.filter(s => s.what.startsWith('chip')).reduce((a, s) => a + s.ma, 0)"), currents(chip)
            print(f"     {env} {what}: the chip takes {ma:.1f} mA, data sheet {limits['idle']} idle, {limits['run']} run", flush=True)
            want(0.98 * limits["idle"] <= ma <= 1.02 * limits["run"], f"battery: {ma} mA of {limits}")
        else:
            await pg.wait_for_function("S.battery && document.querySelector('#batNone').offsetParent", timeout=60000)
            want("No estimate" in await pg.inner_text("#batNone"), "the Battery tab does not say why it has no estimate")
        log = await pg.inner_text("#buildlog")
        want("Ready in" in log and (re.search(r"\d+ bytes", log) or "does not show the chip's memory" in log), f"no memory line: {log!r}")
        want(bool(re.search(r"functions? ran", log)) == ("esp32c6" not in env), f"coverage line: {log!r}")
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/own-{env}-{what}.png")
        want("ran over" not in log + await pg.inner_text("#events"), "a stack of this small sketch is said to run over")
        if not twin:
            t = time.monotonic()
            await pg.click("#stressGo")
            await pg.wait_for_function("!document.querySelector('#stressBox').classList.contains('hidden') && !document.querySelector('#stressGo').disabled", timeout=600000)
            print(f"     {env}: power cuts in {time.monotonic() - t:.0f} s. {log.splitlines()[-1][:150]} | {(await pg.inner_text('#stressBox'))[:120]!r}", flush=True)
        await pg.reload()
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        want(await pg.evaluate("bench.parts.map(p => p.name).join()") == ("key,lamp,sonar" if env in SONAR else "key,lamp,knob" if env in POT else "key,lamp"), "a reload loses the parts")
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
        await pg.click("#addPart")
        await pg.fill('[data-i="1"][data-k="name"]', "flash")
        await pg.keyboard.press("Tab")
        await pg.select_option('[data-i="1"][data-k="kind"]', "m:generic_w25q32")
        await pg.select_option('[data-i="1"][data-role="cs"]', FLASH[env][twin])
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && ['BME280 LIB', 'SPI CORE'].every(t => document.querySelector('#console').innerText.includes(t)) || document.querySelector('#buildlog .bad')", timeout=240000)
        if bad := await pg.evaluate("document.querySelector('#buildlog .bad') ? document.querySelector('#buildlog').innerText.slice(0, 600) : ''"):
            return [*problems, f"{what}: no run: {bad}"]
        line = await pg.evaluate("document.querySelector('#console').innerText.match(/BME280 LIB.*/)[0]")
        part = await pg.evaluate("S.hello.parts.find(p => p.name === 'air')")
        told = await pg.evaluate("Object.fromEntries([...document.querySelectorAll('[data-part=\"air\"][data-input], [data-dev=\"air\"][data-input]')].map(e => [e.dataset.input, e.value]))")
        spi = await pg.evaluate("document.querySelector('#console').innerText.match(/SPI CORE.*/)[0]")
        if ("ok" in spi) == twin:
            problems.append(f"{what}: {spi!r}")
        read = [float(v) for v in re.findall(r"-?[0-9.]+", line.partition("LIB")[2])]
        print(f"     {env} {what}: {line!r}, {spi!r}, bus {part.get('bus')}, card {told}", flush=True)
        want = [float(told[k]) / scale for k, scale in (("temperature_c", 1), ("humidity_pct", 1), ("pressure_pa", 100))]
        if (len(read) == 3 and all(abs(r - w) <= 1 for r, w in zip(read, want, strict=True))) == twin:   # the sketch prints no decimals of the last two
            problems.append(f"{what}: {line!r}")
        if os.environ.get("SHOTS"):
            await pg.click("[data-tab=wiring]") if await pg.query_selector("[data-tab=wiring]") else None
            await pg.screenshot(path=f"{os.environ['SHOTS']}/own-{env}-{what}.png")
    finally:
        await b.close()
    return problems


async def by_hand(pw, chrome: str, port: int, env: str, twin: bool) -> list:
    """An MPU-6050 on two pins that the firmware drives by hand: taken as proposed in the app, picked one by one and exchanged in the twin."""
    problems, what, (sda, scl) = [], "twin" if twin else "app", HAND[env]
    b = await pw.chromium.launch(executable_path=chrome or None, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        await pg.click("#addPart")
        await pg.fill('[data-i="0"][data-k="name"]', "imu")
        await pg.keyboard.press("Tab")
        await pg.select_option('[data-i="0"][data-k="kind"]', "m:generic_mpu6050")
        if twin:
            await pg.select_option('[data-i="0"][data-k="bus"]', "i2c")
            for role, pin in (("sda", scl), ("scl", sda)):
                await pg.select_option(f'[data-i="0"][data-role="{role}"]', pin)
        else:
            await pg.select_option('[data-i="0"][data-k="bus"]', f"i2c:{sda}/{scl}")
        await pg.click("#buildRun")
        await pg.wait_for_function("S.hello && /x -?\\d+ z -?\\d+ mg/.test(document.querySelector('#console').innerText) || document.querySelector('#buildlog .bad')", timeout=240000)
        if bad := await pg.evaluate("document.querySelector('#buildlog .bad') ? document.querySelector('#buildlog').innerText.slice(0, 600) : ''"):
            return [*problems, f"{what}: no run: {bad}"]
        card = pg.locator('[data-part="imu"][data-input="ax_mg"], [data-dev="imu"][data-input="ax_mg"]').first
        await card.evaluate("e => { e.value = 500; for (const t of ['input', 'change']) e.dispatchEvent(new Event(t, { bubbles: true })); }")
        at = await pg.evaluate("S.vt")
        await pg.wait_for_function(f"S.vt > {at + 1.5}", timeout=60000)
        serial = await pg.inner_text("#console")
        read, part = re.findall(r"x (-?\d+) z (-?\d+) mg", serial)[-1], await pg.evaluate("S.hello.parts.find(p => p.name === 'imu')")
        print(f"     {env} {what}: {read}, {re.findall('nobody|who 68', serial)}, bus {part.get('bus')}", flush=True)
        if (read == ("500", "1000") and "who 68" in serial) == twin:
            problems.append(f"{what}: {read}: {serial[-300:]!r}")
        if not twin:   # the part keeps a line low: every read is wrong until it lets go
            for mode, right in (("stretching", False), ("none", True)):
                await pg.click(f'[data-part="imu"][data-fault="{mode}"]')
                at = await pg.evaluate("S.vt")
                await pg.wait_for_function(f"S.vt > {at + 1.5}", timeout=60000)
                now = re.findall(r"x (-?\d+) z (-?\d+) mg", await pg.inner_text("#console"))[-1]
                print(f"     {env} {what}: {mode}: {now}", flush=True)
                if (now == ("500", "1000")) != right:
                    problems.append(f"{what}: wires {mode}: {now}")
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/own-{env}-{what}.png")
        await pg.reload()
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        kept = await pg.evaluate("bench.parts[0]")
        if (kept.get("bus"), kept.get("pins")) != ("i2c", {"sda": scl, "scl": sda} if twin else {"sda": sda, "scl": scl}):
            problems.append(f"{what}: the saved project has {kept}")
    finally:
        await b.close()
    return problems


async def wifi(pw, chrome: str, port: int, env: str, twin: bool) -> list:
    problems, what = [], "twin" if twin else "app"
    b = await pw.chromium.launch(executable_path=chrome or None, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        for key, value in {} if twin else {"ssid": "workshop", "password": "bench-no-7", "port": "8080"}.items():
            await pg.fill(f'[data-net="{key}"]', value)
            await pg.keyboard.press("Tab")
        await pg.click("#buildRun")
        await pg.wait_for_function("(S.hello && /TICK (1\\d|8)/.test(document.querySelector('#console').innerText)) || document.querySelector('#buildlog .bad')", timeout=240000)
        joined = "JOINED workshop" in await pg.inner_text("#console")
        answer = ""
        if joined:
            at = await pg.evaluate("Object.values(S.hello.served_on)[0]")
            r = await asyncio.create_subprocess_exec("curl", "-s", "--noproxy", "*", "--max-time", "20", f"http://127.0.0.1:{at}/", stdout=subprocess.PIPE)
            answer = (await r.communicate())[0].decode()
        print(f"     {env} {what}: joined {joined}, its page {answer!r}", flush=True)
        if joined == twin or (answer == "hello from the workshop") == twin:
            problems.append(f"{what}: joined {joined}, its page {answer!r}: {(await pg.inner_text('#console'))[-300:]!r} {(await pg.inner_text('#buildlog'))[-300:]!r}")
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/own-{env}-{what}.png")
    finally:
        await b.close()
    return problems


async def usb(pw, chrome: str, port: int, env: str, twin: bool) -> list:
    problems, what = [], "twin" if twin else "app"
    b = await pw.chromium.launch(executable_path=chrome or None, args=ALONE)
    try:
        pg = await b.new_page(viewport={"width": 1280, "height": 900})
        pg.on("pageerror", lambda e: problems.append(f"{what}: page error: {e}"))
        await pg.goto(f"http://127.0.0.1:{port}/")
        await pg.wait_for_function("bench.catalog !== null && bench.board", timeout=30000)
        if await pg.is_visible("#usbBox"):
            problems.append(f"{what}: the control shows before a board runs")
        await pg.click("#buildRun")
        await pg.wait_for_function("(S.hello && /TICK 3/.test(document.querySelector('#console').innerText)) || document.querySelector('#buildlog .bad')", timeout=240000)
        if bad := await pg.evaluate("document.querySelector('#buildlog .bad') ? document.querySelector('#buildlog').innerText.slice(0, 600) : ''"):
            return [*problems, f"{what}: no run: {bad}"]
        ticks = []
        for state in ("plugged" if twin else "unplugged", "plugged"):
            if await pg.input_value("#usb") != state:
                await pg.select_option("#usb", state)
                await pg.wait_for_function(f"S.usb === {state!r}", timeout=20000)
            n, at = await pg.evaluate("[S.uart.length, S.vt]")
            await pg.wait_for_function(f"S.vt > {at + 2}", timeout=60000)
            ticks.append(await pg.evaluate("S.uart.length") - n)
        if os.environ.get("SHOTS"):
            await pg.screenshot(path=f"{os.environ['SHOTS']}/own-{env}-{what}.png")
        print(f"     {env} {what}: lines in 2 s without the cable, then with it: {ticks}", flush=True)
        if (ticks[0] <= 1) == twin or ticks[1] < 8:
            problems.append(f"{what}: lines {ticks}")
        if not twin and "USB: a charger" not in await pg.text_content("#events"):
            problems.append("the event log does not name the charger")
        wide = await pg.evaluate("() => { const h = $('usbBox').parentElement; return [h.scrollWidth, h.clientWidth]; }")
        if wide[0] > wide[1]:
            problems.append(f"the line over the board is {wide[0]} px in {wide[1]}")
    finally:
        await b.close()
    return problems


async def one(pw, chrome: str, env: str, first: asyncio.Lock) -> list:
    with tempfile.TemporaryDirectory(prefix="simora-own-") as t:
        project = Path(t) / "customer"
        if env in WRITTEN:
            ini, name, text = WRITTEN[env]
            (project / "src").mkdir(parents=True)
            (project / "platformio.ini").write_text(ini)
            (project / "src" / name).write_text(text)
        else:
            spike = ROOT / "spikes" / ("own-arduino" if env in SENSORS else "i2c-hand" if env in HAND else "own")
            shutil.copytree(spike, project, ignore=shutil.ignore_patterns(".pio", "sim", "gen.py", "sdkconfig.idf*", ".simora"))
            built = spike / ".pio" / "build" / env   # a build that is there already is taken along; on Actions there is none
            if env in (*SENSORS, *HAND) and (built / "firmware.elf").exists():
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
            problems = [p for r in [await (sensor if env in SENSORS else by_hand if env in HAND else wifi if env.startswith("wifi") else usb if env.startswith("usb") else visit)(pw, chrome, port, env, twin) for twin in (False, True)] for p in r]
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
                try:
                    return env, await one(pw, a.chrome, env, first)
                except Exception as ex:   # a wait that ended: say in which project and where, and let the others finish
                    at = [f"{f.name}:{f.lineno}" for f in traceback.extract_tb(ex.__traceback__) if f.filename == __file__]
                    return env, [f"{type(ex).__name__} in {' > '.join(at)}: {str(ex)[:300]}"]
        async with async_playwright() as pw:
            return await asyncio.gather(*(held(pw, e) for e in a.envs))
    results = asyncio.run(every())
    for env, problems in results:
        print(("ok   " if not problems else "FAIL ") + env + "".join("\n     " + p for p in problems))
    print(f"own page: {sum(not p for _, p in results)} of {len(results)} projects")
    return 1 if any(p for _, p in results) else 0


if __name__ == "__main__":
    sys.exit(main())
