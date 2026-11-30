"""The workbench's AI assistant (S3-05): turns a request in plain words into a Verino app, parts and a
running simulation, using the same tools a person has in the page.

The model proposes; the tools decide: every build goes through the build base, every session through the
scenario checks, and the model sees their answers (compiler errors, serial output) before it replies.

Provider: Anthropic's Messages API when ANTHROPIC_API_KEY is set (model: SIMORA_MODEL, default
claude-sonnet-5-5). Without a key the assistant says so and does nothing else. Tests use ScriptedModel.
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

MAX_TURNS = 10          # model calls per user message
API_URL = "https://api.anthropic.com/v1/messages"

SYSTEM = """You are the assistant of Simora's workbench. The user describes a small embedded device; you write
its firmware with Verino and run it on a simulated board, then answer briefly in the user's language.

Verino (C++17, namespace vr, no heap, no exceptions). An app is one file, src/app.cpp:
  #include <verino.h>  and one header per driver, e.g. #include <bme280.h> (class Bme280).
  VR_APP() { ... }  is the entry point; it must never return (loop forever, vr::delay_ms(5) in the loop).
  constexpr vr::I2cBus kI2c{port, sda_pin, scl_pin};  vr::I2c i2c{kI2c};   Driver dev{i2c, address};
  vr::begin(dev) -> bool (call for every driver first; vr::log::fatal("X missing") when false).
  vr::Pin p{pin, vr::Output | vr::Input | vr::InputPullup};  p.high() p.low() p.toggle() p.write(b) p.read()
  p.on_falling([] { flag = true; });  (keep interrupt handlers tiny: set a volatile flag)
  vr::Pwm pwm{pin, hz};  pwm.set_duty_permille(0..1000)
  vr::Every tick{ms};  if (tick) { ... }   (periodic work without blocking)
  vr::log::info/warn/error(fmt, ...)  printf-like: %d %u %x %s %c %.Nf only.  vr::millis()
  Ws2812<N> strip{pin}; strip.set(i, Rgb{r, g, b}); strip.show();   (ESP32 boards only)
STM32 pins are numbers: port * 16 + n (PA0 = 0, PB7 = 23, PC13 = 45). ESP32 pins are GPIO numbers.
Use the driver's own API exactly: call driver_api(name) before using a driver you have not read.

Parts: a sensor chip {name, model, address}; a breakout the user names ("Adafruit BME280") as
{name, module} from list_modules (the module fixes the address, its jumpers allow the others); a simple part
{name, type} with type led, relay, buzzer, servo, button, pir, pot or ldr. Do not choose pins for simple
parts: call wire(board, parts) and use the names of the include/pins.h it returns (#include "pins.h",
pins::LAMP, pins::I2C_SDA, pins::ENV_ADDR). The board's own LED and button are in pins.h too.

Workflow: call board_info for the board (pins, I2C bus, template); list the parts and call wire; write the
whole app; call build_and_run with the app and the same parts; read the serial output it returns. If the
build fails, fix the code and build again. If the output shows a problem, fix it. Use set_input (sensors) or part_input (button 1/0, pir 1/0, pot 0..1, ldr lux) to show the
device reacting (for example a hotter temperature). Keep replies short: what you built, what it shows, what
the user can try in the page (sliders, buttons). Never invent pins: take them from board_info."""

TOOLS = [
    {"name": "board_info", "description": "Pins, I2C bus, pins the page traces, and the starter app of a board.",
     "input_schema": {"type": "object", "properties": {"board": {"type": "string", "enum": ["esp32c3", "esp32", "blackpill"]}},
                      "required": ["board"]}},
    {"name": "list_models", "description": "Sensor and device models Simora simulates (each has a Verino driver of the same name), with their inputs and what they simulate.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "driver_api", "description": "The header of a Verino driver: its class, constructor and methods.",
     "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "build_and_run", "description": "Builds src/app.cpp for the board and runs it live with the parts on the board's I2C bus. Returns the build result and the first seconds of serial output. Replaces the running session and the code in the user's editor.",
     "input_schema": {"type": "object", "properties": {
         "board": {"type": "string", "enum": ["esp32c3", "esp32", "blackpill"]},
         "app_cpp": {"type": "string"},
         "parts": {"type": "array", "items": {"type": "object", "properties": {
             "name": {"type": "string"}, "model": {"type": "string"}, "module": {"type": "string"},
             "type": {"type": "string", "enum": ["led", "relay", "buzzer", "servo", "button", "pir", "pot", "ldr"]},
             "address": {"type": "integer"}, "set": {"type": "object"}}, "required": ["name"]}}},
         "required": ["board", "app_cpp", "parts"]}},
    {"name": "list_modules", "description": "Breakout modules users buy (Adafruit BME280, 128x64 OLED, ...): id, chip model, bus, default address and the jumper options; plus a generic breakout per model.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "wire", "description": "Chooses pins for the parts with Verino's pin solver and returns include/pins.h (the names to use in the app) and notes. build_and_run writes the same pins.h.",
     "input_schema": {"type": "object", "properties": {
         "board": {"type": "string", "enum": ["esp32c3", "esp32", "blackpill"]},
         "parts": {"type": "array", "items": {"type": "object"}}}, "required": ["board", "parts"]}},
    {"name": "part_input", "description": "Acts on a simple part in the running session: button or pir 1/0, pot 0..1, ldr lux; returns the serial output after it.",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string"}, "value": {"type": "number"}},
                      "required": ["part", "value"]}},
    {"name": "set_input", "description": "Changes a simulated sensor input (for example temperature_c) in the running session; returns the serial output of the next seconds.",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string"}, "input": {"type": "string"},
                                                       "value": {"type": "number"}}, "required": ["part", "input", "value"]}},
    {"name": "press", "description": "Presses a button on a pin (low for 0.3 s, then high) in the running session; returns the serial output after it.",
     "input_schema": {"type": "object", "properties": {"pin": {"type": "string"}}, "required": ["pin"]}},
    {"name": "read_serial", "description": "The last lines the firmware printed.",
     "input_schema": {"type": "object", "properties": {"lines": {"type": "integer"}}}},
]


def driver_header(name: str) -> str:
    root = Path(os.environ.get("VERINO_DRIVERS_DIR", "")) / "drivers"
    if not name.replace("-", "").replace("_", "").isalnum():
        return "error: bad driver name"
    hdrs = sorted((root / name / "src").glob("*.h")) if (root / name).is_dir() else []
    if not hdrs:
        return f"error: no driver {name!r}; drivers: {', '.join(sorted(p.name for p in root.iterdir() if p.is_dir()))}"
    return "\n\n".join(f"// {h.name}\n{h.read_text()}" for h in hdrs)[:12000]


class AnthropicModel:
    def __init__(self, key: str, model: str | None = None):
        self.key, self.model = key, model or os.environ.get("SIMORA_MODEL", "claude-sonnet-5-5")

    def __call__(self, messages: list) -> dict:
        body = json.dumps({"model": self.model, "max_tokens": 8000, "system": SYSTEM, "tools": TOOLS,
                           "messages": messages}).encode()
        req = urllib.request.Request(API_URL, data=body, headers={
            "x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as ex:
            raise RuntimeError(f"model API answered {ex.code}: {ex.read()[:300].decode(errors='replace')}")


class ScriptedModel:
    """Replies from a list (tests): each item is the content list of one assistant message."""
    def __init__(self, script: list):
        self.script, self.seen = list(script), []

    def __call__(self, messages: list) -> dict:
        self.seen.append(json.loads(json.dumps(messages)))
        content = self.script.pop(0)
        return {"content": content, "stop_reason": "tool_use" if any(c["type"] == "tool_use" for c in content) else "end_turn"}


def default_model():
    script = os.environ.get("SIMORA_SCRIPTED_MODEL")   # tests and demos: a JSON list of assistant contents
    if script:
        return ScriptedModel(json.loads(Path(script).read_text()))
    key = os.environ.get("ANTHROPIC_API_KEY")
    return AnthropicModel(key) if key else None


class Agent:
    """One conversation. tools: an object with async methods named as TOOLS (the workbench's Bench)."""
    def __init__(self, tools, model, say):
        self.tools, self.model, self.say = tools, model, say   # say(dict): a message to the page
        self.messages = []

    async def ask(self, text: str):
        import asyncio
        if self.model is None:
            self.say({"t": "chat", "role": "assistant", "text":
                      "The assistant needs a model: start `simora app` with ANTHROPIC_API_KEY set (and optionally "
                      "SIMORA_MODEL). Until then, edit the code and press Build & run."})
            return
        self.messages.append({"role": "user", "content": text})
        for _ in range(MAX_TURNS):
            try:
                reply = await asyncio.to_thread(self.model, self.messages)
            except Exception as ex:
                self.say({"t": "chat", "role": "error", "text": f"model call failed: {ex}"})
                self.messages.pop()
                return
            content = reply.get("content", [])
            self.messages.append({"role": "assistant", "content": content})
            for c in content:
                if c["type"] == "text" and c["text"].strip():
                    self.say({"t": "chat", "role": "assistant", "text": c["text"]})
            uses = [c for c in content if c["type"] == "tool_use"]
            if not uses:
                return
            results = []
            for u in uses:
                self.say({"t": "chat", "role": "tool", "name": u["name"], "text": _brief(u)})
                try:
                    fn = getattr(self.tools, "tool_" + u["name"])
                    out = await fn(**(u.get("input") or {}))
                except Exception as ex:
                    out = f"error: {ex}"
                results.append({"type": "tool_result", "tool_use_id": u["id"],
                                "content": out if isinstance(out, str) else json.dumps(out)[:20000]})
            self.messages.append({"role": "user", "content": results})
        self.say({"t": "chat", "role": "error", "text": f"stopped after {MAX_TURNS} steps"})


def _brief(u: dict) -> str:
    a = u.get("input") or {}
    if u["name"] == "build_and_run":
        return f"build and run on {a.get('board')} with {', '.join(p.get('model', '?') for p in a.get('parts', []))}"
    if u["name"] == "set_input":
        return f"{a.get('part')}.{a.get('input')} = {a.get('value')}"
    return ", ".join(f"{k}={v}" for k, v in a.items()) or u["name"]
