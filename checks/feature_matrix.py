# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Every Verino feature on every board of the workbench: python checks/feature_matrix.py [--boards a,b] [--features a,b] [--table docs/features.md].

One small app a feature, built and run as the page does; the lines it prints hold numbers that the check compares with what the inputs give
(a formula, never a recorded value). Each app has a twin with one line changed, which must not pass. "no" = the board refuses the feature with
a sentence, before or at the build or in the app's own log; "FAIL" = it runs and is wrong, or stays silent. Needs scripts/env.sh."""
import argparse, asyncio, json, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simora.appboards import BOARDS  # noqa: E402
from simora.bench import Bench  # noqa: E402
from simora.build import BuildPool  # noqa: E402
from simora.serve import _handle_client_message  # noqa: E402

FAN_RPM = 3000   # the fan4 part at full speed (its default), two pulses a turn
HEAD = '#include <verino.h>\n#include "pins.h"\n'


def near(want: float, tolerance: float):
    """The last "is <number>" lines hold want within tolerance (a fraction, or an absolute number from 1 on)."""
    def ok(run, msgs) -> str:
        got = [float(m[1]) for _, line in run.uart if (m := re.search(r"\bis (-?[\d.]+)", line))][-2:]
        slack = tolerance if tolerance >= 1 else abs(want) * tolerance
        return "" if got and all(abs(g - want) <= slack for g in got) else f"{got} for {want:g}"
    return ok


def says(text: str):
    return lambda run, msgs: "" if any(text in line for _, line in run.uart) else f"no line {text!r} (last: {run.uart[-1][1] if run.uart else 'nothing'})"


def both(*checks):
    return lambda run, msgs: next((why for c in checks if (why := c(run, msgs))), "")


def can_frame(can_id: int, first: int):
    def ok(run, msgs) -> str:
        got = [f for f in getattr(run.services.get("can"), "frames", []) if f.get("id") == can_id]
        return "" if got and list(got[-1]["data"])[:1] == [first] else f"frames {got[-2:]} for 0x{can_id:x} [{first}]"
    return ok


def together(run, msgs) -> str:
    """Every number of the last "ALL" line against what the inputs give (the timer: the middle of the last five), the lamp's frequency and what came to the broker."""
    lines = [{k: float(v) for k, v in re.findall(r"(\w+)=(-?[\d.]+)", x)} for _, x in run.uart if "ALL " in x][-5:]
    got = {**lines[-1], "timer": sorted(x.get("timer", 0) for x in lines)[len(lines) // 2]} if lines else {}
    want = {"i2c": (31.5, 0.11), "spi": (-20.0, 0.11), "adc": (1650, 60), "timer": (1000, 12), "task": (10, 1.01), "irq": (1, 0), "flash": (1, 0), "net": (1, 0)}
    if "stream" in got:
        want["stream"] = (20000, 1100)   # samples come in groups of up to 10 ms, of the 200 ms that are counted
    bad = [f"{k} {got.get(k)} for {w:g}" for k, (w, slack) in want.items() if k not in got or abs(got[k] - w) > slack]
    seen = [str(m["payload"]) for m in getattr(run.services.get("mqtt"), "messages", []) if m["topic"] == "all/i2c"]
    if not seen or abs(float(seen[-1]) - 31.5) > 0.11:
        bad.append(f"broker has {seen[-1:]} for 31.5")
    return "; ".join(bad) or pwm_hz(500)(run, msgs)


def pwm_hz(want: float):
    def ok(run, msgs) -> str:
        got = [m["hz"] for m in msgs if m.get("t") == "pwm"][-1:]
        return "" if got and abs(got[0] - want) < want / 100 else f"{got} Hz for {want:g}"
    return ok


ALL_PARTS = [{"name": "env", "model": "bme280", "address": 118}, {"name": "rtd", "model": "max31865"}, {"name": "pot", "type": "pot"},
             {"name": "lamp", "type": "fan"}, {"name": "key", "type": "button"}]
ALL_INPUTS = [{"t": "set", "part": "env", "input": "temperature_c", "value": 31.5}, {"t": "set", "part": "rtd", "input": "temperature_c", "value": -20},
              {"t": "part", "name": "pot", "value": 0.5}, {"t": "part", "name": "key", "value": 1}]
ALL_APP = HEAD + """#include <verino_mqtt.h>
#include <verino_net.h>
#include <verino_rtos.h>
#include <verino_settings.h>
#include <bme280.h>
#include <max31865.h>
#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif
namespace {
vr::I2c i2c{vr::I2cBus{pins::I2C_PORT, pins::I2C_SDA, pins::I2C_SCL}};
Bme280 env{i2c, pins::ENV_ADDR};
vr::Spi spi{vr::SpiBus{pins::SPI_PORT, pins::SPI_CLK, pins::SPI_MOSI, pins::SPI_MISO}};
Max31865 rtd{spi, pins::RTD_CS, 100, 430};
vr::AnalogIn pot{pins::POT};
vr::Pwm lamp{pins::LAMP, 500};
vr::Pin key{pins::KEY, vr::InputPullup};
vr::Settings cfg{"all"};
vr::net::Mqtt mqtt;
volatile uint32_t ticks = 0, presses = 0;
vr::Timer timer{vr::khz(1), [] { ticks = ticks + 1; }};
vr::Queue<uint32_t, 32> beats;
vr::Task<2048> beat{"beat", 5, [] { vr::Every t{100}; uint32_t n = 0; for (;;) { if (t) beats.send(++n); vr::delay_ms(5); } }};
}  // namespace
VR_APP() {
  if (!vr::begin(env)) vr::log::warn("no BME280");
  if (!vr::begin(rtd)) vr::log::warn("no MAX31865");
  key.on_falling([] { presses = presses + 1; });
  lamp.set_duty_permille(250);
#ifdef ESP_PLATFORM
  vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD});
#else
  vr::net::begin(vr::net::W5500{spi, pins::ETH_CS});
#endif
  beat.start();
  vr::net::Mqtt::Options opt;
  opt.client_id = "all";
  uint32_t last = vr::millis(), seen = 0, saves = 0;
  for (;;) {
    mqtt.poll();
    vr::delay_ms(5);
    const uint32_t now = vr::millis(), took = now - last;
    if (took < 1000) continue;
    last = now;
    const uint32_t t = ticks;
    uint32_t got = 0;
    while (beats.receive(0)) ++got;
    if (vr::net::up() && !mqtt.connected()) mqtt.connect("10.0.2.100", 1883, opt);
    const auto e = env.read();
    const auto r = rtd.read();
    const auto p = pot.read_mv();
    const bool kept = cfg.set("n", ++saves) == vr::Err::Ok && cfg.get<uint32_t>("n").value_or(0) == saves;
    char text[16];
    vr::format(text, sizeof text, "%.1f", e ? e->temperature_c : -99.0f);
    if (mqtt.connected()) mqtt.publish("all/i2c", text);
    vr::log::info("ALL i2c=%s spi=%.1f adc=%d timer=%u task=%u irq=%u flash=%d net=%d", text, r ? r->temperature_c : -99.0f, p ? int(*p) : -1,
                  unsigned((t - seen) * 1000 / took), unsigned((got * 1000 + took / 2) / took), unsigned(presses), kept, vr::net::up());
    seen = t;
  }
}
"""

STREAM_APP = ALL_APP   # the stream owns the ADC, so the pot is read from it: its middle value, and the rate over 200 ms
for _old, _new in (("vr::AnalogIn pot{pins::POT};", "vr::AnalogStream pot{pins::POT, vr::khz(20)};"),
                   ("const auto p = pot.read_mv();", """uint16_t raw[64] = {};
    size_t n = 0, k;
    while (pot.read(raw, 64)) {}
    const uint32_t t0 = vr::millis();
    while (vr::millis() - t0 < 200) if ((k = pot.read(raw, 64)) != 0) n += k;"""),
                   (" net=%d\"", " net=%d stream=%u\""), ("p ? int(*p) : -1", "int(pot.to_mv(raw[0]))"), ("vr::net::up());\n    seen", "vr::net::up(), unsigned(n * 5));\n    seen")):
    assert STREAM_APP.count(_old) == 1, _old
    STREAM_APP = STREAM_APP.replace(_old, _new)

# name: (app, (twin's old text, new text), parts (their pins are found as on the page), what the user does, virtual seconds, the check)
FEATURES = {
    "timer": (HEAD + """volatile uint32_t ticks = 0;
vr::Timer t{vr::khz(1), [] { ticks = ticks + 1; }};
VR_APP() { uint32_t last = 0; for (;;) { vr::delay_ms(1000); uint32_t n = ticks; vr::log::info("is %u", unsigned(n - last)); last = n; } }
""", ("vr::khz(1)", "vr::hz(500)"), [], [], 4.2, near(1000, 0.01)),
    "pwm set_hz": (HEAD + """vr::Pwm p{pins::P, 1000};
VR_APP() { p.set_duty_permille(500); vr::delay_ms(500); p.set_hz(2500); p.set_duty_permille(500); for (;;) vr::delay_ms(100); }
""", ("p.set_hz(2500);", ""), [{"name": "p", "type": "fan"}], [], 2.0, pwm_hz(2500)),
    "counter": (HEAD + """vr::Pwm full{pins::FAN_PWM, 25000};
vr::Counter c{pins::FAN_TACH, vr::Counter::Edge::Falling};
VR_APP() { full.set_duty_permille(1000); uint32_t last = 0; for (;;) { vr::delay_ms(1000); uint32_t n = c.count(); vr::log::info("is %u", unsigned(n - last)); last = n; } }
""", ("full.set_duty_permille(1000)", "full.set_duty_permille(500)"), [{"name": "fan", "type": "fan4"}], [], 12.0, near(FAN_RPM * 2 / 60, 3)),
    "encoder": (HEAD + """vr::Encoder e{pins::KNOB_A, pins::KNOB_B};
VR_APP() { for (;;) { vr::delay_ms(200); vr::log::info("is %d", int(e.position())); } }
""", ("e.position()", "e.position() / 2"), [{"name": "knob", "type": "encoder"}],
                [{"t": "part", "name": "knob", "input": "turn", "value": 5}], 2.0, near(20, 1)),   # four counts a detent
    "analog stream": (HEAD + """vr::AnalogStream s{pins::POT, vr::khz(20)};
VR_APP() { vr::Every report{1000}; uint32_t n = 0; uint16_t buf[64]; for (;;) { size_t k = s.read(buf, 64); n += k; if (!k) vr::delay_ms(1);
  if (report) { vr::log::info("is %u", unsigned(n)); n = 0; } } }
""", ("vr::khz(20)", "vr::khz(25)"), [{"name": "pot", "type": "pot"}], [], 4.2, near(20000, 0.02)),
    "settings": (HEAD + """#include <verino_settings.h>
#include <verino_watchdog.h>
vr::Settings cfg{"app"};
VR_APP() { uint32_t boots = cfg.get<uint32_t>("boots").value_or(0) + 1; cfg.set("boots", boots); vr::log::info("boot %u", unsigned(boots)); vr::delay_ms(100);
  if (boots < 3) vr::restart();
  for (;;) vr::delay_ms(100); }
""", ('cfg.set("boots", boots);', ""), [], [], 4.0, says("boot 3")),
    "can": (HEAD + """#include <verino_can.h>
vr::Can can{pins::CAN, 500000};
VR_APP() { vr::can::Frame in; for (;;) if (can.receive(in, 50) && in.id == 0x200) { vr::log::info("is %u", unsigned(in.data[0]));
  if (can.send(vr::can::Frame(0x201, 1, {uint8_t(in.data[0] + 1)})) == vr::Err::Ok) vr::log::info("answered"); } }
""", ("in.data[0] + 1", "in.data[0] + 2"), [], [{"t": "can", "frame": {"id": 0x200, "data": [42], "ext": False}}], 2.0,
            both(near(42, 1e-6), can_frame(0x201, 43))),
    "modbus": (HEAD + """#include <verino_modbus.h>
vr::Uart uart{pins::UART_RS485, 9600};
vr::Rs485 bus{uart, pins::RS485_DE};
vr::modbus::Master mb{bus};
VR_APP() { uint16_t v[2]; for (;;) { if (mb.read_input(1, 0, 2, v) == vr::Err::Ok) vr::log::info("is %u", v[0] + v[1]); vr::delay_ms(300); } }
""", ("v[0] + v[1]", "v[0]"), [], [{"t": "modbus", "device": "meter", "table": "input", "start": 0, "values": [2455]}], 3.0, near(2455 + 500, 1e-6)),
    "BLE with a network": (HEAD + """#include <verino_ble.h>
#include <verino_net.h>
#ifndef VR_WIFI_SSID
#define VR_WIFI_SSID ""
#define VR_WIFI_PASSWORD ""
#endif
VR_APP() { vr::ble::begin("both"); vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}, 1000);
  for (;;) { vr::log::info("is %d", vr::ble::connected() * 2 + vr::net::up()); vr::delay_ms(300); } }
""", ("vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}, 1000)", "(void)0"), [], [{"t": "ble", "action": "connect"}], 5.0, near(3, 0.01)),
    "rtos": (HEAD + """#include <verino_rtos.h>
vr::Queue<uint32_t, 8> q;
vr::Mutex m;
vr::Signal up;
uint32_t sum = 0;
vr::Task<3072> t{"feeder", 5, [] { up.give(); for (uint32_t k = 1; k <= 10; ++k) { { vr::Lock l{m, 100}; sum += k; } q.send(k, 100); vr::delay_ms(20); } }};
VR_APP() { t.start(); if (!up.wait(1000)) vr::log::error("no signal"); uint32_t got = 0; for (int k = 0; k < 10; ++k) if (auto v = q.receive(1000)) got += *v;
  vr::Lock l{m, 100}; vr::log::info("is %u", unsigned(got + sum)); for (;;) vr::delay_ms(100); }
""", ("k <= 10", "k <= 9"), [], [], 3.0, near(110, 1e-6)),   # 1 + ... + 10, twice
    "watchdog": (HEAD + """#include <verino_watchdog.h>
VR_APP() { vr::log::info("start after %s", vr::reset_name(vr::reset_reason())); if (vr::reset_reason() == vr::Reset::Watchdog) for (;;) vr::delay_ms(100);
  vr::watchdog::begin(1000); for (int i = 0; i < 3; ++i) { vr::delay_ms(600); vr::watchdog::feed(); } vr::log::info("hang"); for (;;) { vr::delay_ms(10); } }
""", ("vr::delay_ms(10); }", "vr::delay_ms(10); vr::watchdog::feed(); }"), [], [], 5.0, says("start after watchdog")),
    "light sleep": (HEAD + """#include <verino_sleep.h>
VR_APP() { for (;;) { uint32_t t = vr::millis(); vr::sleep::light(500); vr::log::info("is %u", unsigned(vr::millis() - t)); vr::delay_ms(50); } }
""", ("light(500)", "light(300)"), [], [], 3.0, near(500, 0.05)),
    "all together": (ALL_APP, ("rtd{spi, pins::RTD_CS", "rtd{spi, pins::LAMP"), ALL_PARTS, ALL_INPUTS, 10.0, together),
    "all with an ADC stream": (STREAM_APP, ("pot{pins::POT, vr::khz(20)}", "pot{pins::POT, vr::khz(25)}"), ALL_PARTS, ALL_INPUTS, 10.0, together),
    "deep sleep": (HEAD + """#include <verino_settings.h>
#include <verino_sleep.h>
vr::Settings cfg{"app"};   // not VR_KEEP: some chips keep no memory in their deepest sleep
VR_APP() { uint32_t n = cfg.get<uint32_t>("n").value_or(0) + 1; cfg.set("n", n); vr::log::info("start %u", unsigned(n)); vr::delay_ms(50);
  if (n < 3) vr::sleep::deep(500);
  for (;;) vr::delay_ms(100); }
""", ("vr::sleep::deep(500)", "vr::sleep::light(500)"), [], [], 4.0, says("start 3")),
}


async def attempt(board: str, app: str, parts: list, do: list, seconds: float, check, pool: BuildPool) -> tuple:
    """("ok" | "no" | "FAIL", why)"""
    msgs = []
    with tempfile.TemporaryDirectory(prefix="simora-feature-") as tmp:
        bench = Bench(Path(tmp), pool, msgs.append)
        try:
            r = await bench.build_run(board, {"src/app.cpp": app}, parts)
            if not r["ok"]:
                text = " ".join(map(str, r.get("errors") or [])) or str(r.get("error"))
                told = re.search(r'static assertion failed: (vr::.*)|#error "?([^"|]*)', text)
                return ("no", (told[1] or told[2])[:200]) if told else ("no", text[:200]) if r.get("error") and not r.get("errors") else ("FAIL", (text if r.get("errors") else str(r)[-900:])[:900])
            await bench.wait_vt(1.0)
            for m in do:
                _handle_client_message(bench.sess, json.dumps(m))
            await bench.wait_vt(seconds)
            why = check(bench.sess.run, msgs) or str(bench.sess.error or "")
            refused = next((line for _, line in bench.sess.run.uart if re.match(r"\[[EF]\]", line)), "")
            return ("ok", "") if not why else ("no", refused[:200]) if refused else ("FAIL", why[:300])
        except ValueError as e:
            return "no", str(e)[:200]
        finally:
            await bench.stop_session()


def table(result: dict) -> str:
    names = list(FEATURES)
    rows = [f"| {BOARDS[b]['label']} | " + " | ".join({"ok": "yes", "no": "no"}.get(result[b][f][0], "**fails**") for f in names) + " |" for b in sorted(result)]
    whys = sorted({f"- {f}: {result[b][f][1]}" for b in result for f in names if result[b][f][0] == "no"})
    return "\n".join(["# Verino's features checked on every board in the simulator", "",
                      "Written by `python3 checks/feature_matrix.py --table docs/features.md`; do not edit. Each app's numbers are compared with a formula, and its",
                      "twin must fail. Nothing here was compared with real hardware.", "",
                      "| Board | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|", *rows, "", "Refused, with these words:", "", *whys, ""])


def read(logs: list) -> dict:
    result, names = {}, {f.replace(" ", "-"): f for f in FEATURES}
    for log in logs:
        last = None
        for line in log.read_text().splitlines():
            if (m := re.search(r"(?:^|Z )(ok|no|FAIL) +(\S+) (\S+) \(\d+ s\)$", line)) and m[3] in names:
                last = (m[2], names[m[3]])
                result.setdefault(last[0], {})[last[1]] = (m[1], "")
            elif last and re.match(r"(?:\S+Z )? {7}\S", line):
                result[last[0]][last[1]] = (result[last[0]][last[1]][0], line.split("       ", 1)[1].strip())
                last = None
    return result


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boards", default=",".join(BOARDS))
    ap.add_argument("--features", default=",".join(FEATURES))
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--table", type=Path, help="write docs/features.md (only with every board and feature)")
    ap.add_argument("--read", nargs="*", type=Path, help="make the table from the output of earlier runs, later files win, and run nothing")
    a = ap.parse_args()
    if a.read:
        result = read(a.read)
        missing = [f"{b} {f}" for b in BOARDS for f in FEATURES if f not in result.get(b, {})]
        if missing:
            sys.exit(f"no result for {len(missing)}: {', '.join(missing[:8])}")
        text = table(result)   # CI hides lines with vr:: in public logs: the table that is there keeps those words
        old = a.table.read_text().splitlines() if a.table.exists() else []
        for f in re.findall(r"(?m)^- ([^:\n]+): $", text):
            text = text.replace(f"- {f}: \n", "".join(f"{x}\n" for x in old if x.startswith(f"- {f}: ") and x.strip() != f"- {f}:" and x not in text) or f"- {f}: \n")
        a.table.write_text(text)
        return 0
    pool, gate, result, t0 = BuildPool(), asyncio.Semaphore(a.jobs), {}, time.time()

    async def one(board, name):
        app, (old, new), spec, do, seconds, check = FEATURES[name]
        if name.startswith("all ") and not board.startswith(("esp32", "xiao_esp32")):   # the others have their network on SPI, beside the MAX31865
            spec = [*spec, {"name": "eth", "model": "w5500"}]
        assert app.count(old) == 1, f"{name}: the twin's text is not there once"
        async with gate:
            try:
                how, why = await attempt(board, app, spec, do, seconds, check, pool)
                if how == "ok" and (await attempt(board, app.replace(old, new), spec, do, seconds, check, pool))[0] == "ok":
                    how, why = "FAIL", "the twin passes too"
            except ValueError as e:
                how, why = "no", str(e)[:200]
            except Exception as e:   # the rest goes on
                how, why = "FAIL", f"{type(e).__name__}: {e}"[:300]
        result.setdefault(board, {})[name] = (how, why)
        print(f"{how:4} {board} {name.replace(' ', '-')} ({time.time() - t0:.0f} s)" + (f"\n       {why}" if why else ""), flush=True)
    await asyncio.gather(*(one(b, f) for b in a.boards.split(",") for f in a.features.split(",")))
    if a.table:
        a.table.write_text(table(result))
    n = {h: sum(v[0] == h for b in result.values() for v in b.values()) for h in ("ok", "no", "FAIL")}
    print(f"features: {n['ok']} ok, {n['FAIL']} failed, {n['no']} refused")
    return 1 if n["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
