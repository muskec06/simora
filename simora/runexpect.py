# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Expectations of a step: found or not, and the hint when it is not (a part of runner.Run)."""
import re

from .runutil import board_pins
from .services.mqtt import topic_matches

NEAR = 6   # characters of a pattern that must fit before a line counts as near


def nearest(pattern: str, lines: list) -> str:
    """The last line that fits the longest beginning of the pattern (at least NEAR characters), "" when none does: it shows which value was wrong."""
    for n in range(len(pattern) - 1, NEAR - 1, -1):
        try:
            begins = re.compile(pattern[:n])
        except re.error:   # cut inside a group or a class
            continue
        if hit := next((x for x in reversed(lines) if begins.search(x)), ""):
            return hit
    return ""


SETUP_NOTES = {   # what a model says is missing ("chip setup: timer0 lacks WKEN") in the words of the failure
    **{bit: f"{bit} is not set, so the flash refused (ISPFF)" for bit in ("ISPEN", "APUEN", "LDUEN", "CFGUEN", "SPUEN")},
    "WKEN": "its interrupt came in power-down, but its wake-up (WKEN) is not enabled",
    "a running source": "it should wake the chip, but its clock stops in power-down (LIRC and LXT go on)",
    "a cleared wake flag": "its wake-up flag is still set, so the chip did not go to power-down again",
    "PDEN": "WFI with SLEEPDEEP but without CLK_PWRCTL PDEN: the chip only idled",
    "SLEEPDEEP": "WFI with CLK_PWRCTL PDEN but without SLEEPDEEP (SCB SCR): the chip only idled",
    "ears while the chip sleeps": "what came in power-down was lost: the UART had no clock (LXT or LIRC) and WKDATEN did not wake the chip",
    "DWKCOMP": "the byte that woke the chip was lost: UART_DWKCOMP is 0 or not below the baud divider",
    "a read in time": "a byte came while the receive buffer was still full and is lost (overrun): read sooner, by interrupt or DMA, or into a larger buffer",
    "a baud rate": "BAUD was never written, so the line runs at the rate of the reset (UART clock / 64, 1.25 Mbaud from PLL3)",
    "a transceiver that drives": "a byte was sent while the RS-485 driver was off (DE low): nobody heard it",
    "a transceiver that drives to the end": "DE went low before the last byte was out: wait until its stop bit is out (TC on the STM32, uart_wait_tx_done on the ESP32, UART_WAIT_TX_EMPTY on Nuvoton), or let the UART drive the pin (DEM, AUD)",
    "a transceiver that listens": "a byte came while DE was still high: the RS-485 receiver was off",
    "an exact baud rate": "auto-baud loads the measured clocks into BRD and the divider adds 2, so at this speed the rate is 2 % or more too low: take 2 off UART_BAUD after the measurement",
    "ADEN": "it was started without its power, ADCR ADEN: nothing is converted (ADC_POWER_ON before ADC_Open, which calibrates)",
    "LXT": "the RTC's clock does not run (LXTEN, or LIRCEN with RTC_LXTCTL C32KS), so it does not start",
    "INIT": "the RTC was used before it was started (RTC_INIT 0xa5eb1357, RTC_Open)",
    "PROTEN": "a word came or was written while no protocol was on (USCI_CTL FUNMODE, then USCI_PROTCTL PROTEN)",
    "FUNMODE 0": "USCI_CTL went from one protocol to another without FUNMODE 0 between them: close the first one (UUART_Close, USPI_Close)",
    "FUNMODE 2": "a byte came for a UART, but the USCI is set up as an SPI or an I2C",
    "room for a third word": "received bytes were lost: the USCI's buffer holds two, and they were not read in time",
    "EDGEDET": "bytes came, but the start bit's falling edge triggers nothing (USCI_DATIN0 EDGEDET, 2)",
    "WAKECNT": "the byte that woke the chip was lost: UUART_PROTCTL WAKECNT is 0",
    "LSB first": "the UART sent its words with the highest bit first (USCI_LINECTL LSB is 0): the other side reads them mirrored",
    "DATOINV 0": "the line idles low (USCI_LINECTL DATOINV): the other side sees no byte",
    "ININV 0": "the received line is turned over (USCI_DATIN0 ININV): nothing is understood",
    "ININV like the sender": "the sender turns its line over (DATOINV), the receiver does not (ININV), or the other way round",
    "LINECTL 0x800": "the USCI is set up for words that are not 8 bits with the highest first (UI2C_LINECTL, 0x800): no I2C part understands them",
    "TMCNTEN": "auto-baud measured nothing: the timing counter is off (UUART_BRGEN TMCNTEN)",
    "four falling edges": "auto-baud needs four falling edges two bits apart after the start bit: the byte 0x55",
    "CLKDIV like DSCNT": "auto-baud puts the measured time into CLKDIV, which fits only when CLKDIV and DSCNT were the same before (and PDSCNT 0)",
    "CAPINEN": "an edge came, but the pin's capture input is off (CAPINEN)",
    "an active nCTS": "flow control holds the sender: nCTS is not active",
    "time to send its last byte": "the chip went to power-down while a byte was still being sent",
}


def request_name(n: int) -> str:
    """A number in the M031's PDMA_REQSELn (manual 6.6.7) as the unit's name: 5 -> UART0_RX"""
    if n in (20, 32, 33, 34, 35):
        return "the ADC" if n == 20 else f"TIMER{n - 32}"
    if 21 <= n <= 26:
        return f"PWM{(n - 21) // 3}'s capture {(n - 21) % 3 * 2}/{(n - 21) % 3 * 2 + 1}"
    unit = {10: "USCI0", 12: "USCI1", 16: "QSPI0", 18: "SPI0"}.get(n & ~1) or f"UART{(n - 4) // 2 if n < 10 else (n - 30) // 2}"
    return f"{unit}_{'RX' if n & 1 else 'TX'}"


def setup_note(lacks: str) -> str:
    if lacks in SETUP_NOTES:
        return SETUP_NOTES[lacks]
    last = lacks.split()[-1]
    if m := re.match(r"the rate of the other side (\d+) not (\d+)", lacks):
        return f"this UART runs at {m[2]} baud and the other side at {m[1]} (`baud` of the service): bytes come broken"
    if m := re.match(r"a finished conversion (\d+) of (\d+) ms", lacks):
        return f"the DS18B20 was read {m[1]} ms after the start of a conversion that takes {m[2]} ms: a real part still answers with the value from before (85 C after power-up)"
    if m := re.match(r"a channel for request (\d+)", lacks):
        return f"{request_name(int(m[1]))} asks for a transfer, but no channel that is on has it as its source (PDMA_REQSELn, CHCTL)"
    if m := re.match(r"a channel for source (\d+)", lacks):
        from .engines.renode import IMXRT_UART_DMA
        who = {s + k: f"LPUART{i}'s {('transmitter', 'receiver')[k]}" for i, s in IMXRT_UART_DMA.items() for k in (0, 1)}.get(int(m[1]), "a unit")
        return f"{who} asks for a transfer, but no channel that is on has source {m[1]} (DMAMUX CHCFG)"
    if m := re.match(r"a clock of 48 MHz not (\d+) kHz", lacks):
        return f"the USB unit's clock is {int(m[1]) / 1000:g} MHz, so no computer finds the device: it has to be 48 MHz within 0.25 % (PLLQ of the main PLL, or what CK48MSEL or CLK48SEL chooses)"
    for start, text in (("a place on", f"the {last} has no such unit"), ("an erased word", f"programmed over a word that was not erased ({last})"),
                        ("OPMODE of", f"channel {last} got a request, but has no table to work on (OPMODE)"),
                        ("TXTYPE", f"channel {last} is of burst type: one request of the unit moves a whole burst (TXTYPE single is for units)"),
                        ("an aligned", f"channel {last}'s address does not fit its width (TXWIDTH): it stops"), ("channel ", f"this chip has no channel {last}"),
                        ("PDMA enable", f"a PDMA channel waits for it, but {last} is off"), ("analog ", f"{lacks[7:]} is not in analog mode"), ("output ", f"{lacks[7:]} is an input (GPIO direction)"),
                        ("unlock ", f"{lacks[7:]} was written while the registers are locked: ignored (SYS_UnlockReg)")):
        if lacks.startswith(start):
            return text
    if lacks.startswith("text "):   # Samd21*.cs says it in full
        return lacks[5:]
    if lacks == "GCLK":
        return "the unit's generic clock is off (GCLK_CLKCTRL, or its generator)"
    return "the unit's clock is off" if "clock" in lacks else "the unit is not enabled" if "ENABLE" in lacks else f"no pin carries {lacks.replace(' ', ', ')}"

SCANNED = 8   # more addresses than this on one bus without an answer: the firmware looks for whatever is there


def missing_select(pins: dict, known: set) -> str:
    """The chip select of the missing part: of the pins that no part has the one that was low for the most of its bytes, "" when none was."""
    return max((p for p in pins if p not in known), key=lambda p: pins[p], default="")


def spi_notes(sent: dict, known: set, with_parts: set) -> list:
    """What to tell about SPI bytes that no part got. sent: {bus: (bytes, {pin: (bytes while it was low, times it fell for them)})}, as an engine's
    spi_nobody() has it; known: board_pins(); with_parts: the buses of the board's parts. On a bus with parts bytes without any are no fault: an SD card starts with 80 clocks and no chip select."""
    out = []
    for bus, (_, pins) in sent.items():
        if cs := missing_select(pins, known):
            talks = f"the firmware talks with {cs} low" if pins[cs][0] else f"the firmware lets the unit drive {cs} as a chip select"
            out.append(f"{bus}: {talks} and no part is there: is one missing under board: parts (bus: {bus}, cs: {cs}), or on another chip select or bus?")
        elif bus not in with_parts:
            out.append(f"{bus}: the firmware sends bytes and no part is on this bus: is one missing under board: parts?")
    return out


class Expectations:
    def _dac(self, name: str):
        """(last, min, max) mV of a DAC pin over the step window (the value held when it began counts), or None."""
        ev = [(mv, at) for p, mv, at in self.dac_events if p == name]
        before = [mv for mv, at in ev if at < self._pin_since - 1e-9]
        vals = before[-1:] + [mv for mv, at in ev if self._pin_since - 1e-9 <= at <= getattr(self, "_pin_until", at) + 1e-9]
        return (vals[-1], min(vals), max(vals)) if vals else None

    def _pwm(self, name: str):
        """(duty %, Hz) of the last full period of a pin since the step began, or None."""
        ev = [(lv, at) for pin, lv, at, prev in self.pin_events
              if pin == name and self._pin_since - 1e-9 <= at <= getattr(self, "_pin_until", at) + 1e-9 and prev is not None and prev != lv]
        rises = [i for i, (lv, _) in enumerate(ev) if lv == 1]
        for a, b in zip(reversed(rises[:-1]), reversed(rises[1:])):
            falls = [at for lv, at in ev[a + 1:b] if lv == 0]
            if falls:
                period = ev[b][1] - ev[a][1]
                if period > 0:
                    return 100.0 * (falls[0] - ev[a][1]) / period, 1.0 / period
            break
        return None

    def _ws2812(self, name: str):
        """The last complete WS2812 frame on a pin since the step began: bytes as sent (GRB per LED), or None.
        A bit is a high pulse (1: longer than 0.55 us); a frame ends with the line low for 50 us or more."""
        ev = [(lv, at) for pin, lv, at, prev in self.pin_events
              if pin == name and self._pin_since - 1e-9 <= at <= getattr(self, "_pin_until", at) + 1e-9 and prev is not None and prev != lv]
        frames, bits, rise, last = [], [], None, None
        for lv, at in ev:
            if lv == 1:
                if last is not None and at - last >= 50e-6 and bits:
                    frames.append(bits)
                    bits = []
                rise = at
            elif rise is not None:
                bits.append(1 if at - rise > 0.55e-6 else 0)
                last, rise = at, None
        if bits and last is not None and self.vt - last >= 50e-6 and rise is None:
            frames.append(bits)
        for f in reversed(frames):
            if len(f) % 8 == 0:
                return bytes(int("".join(map(str, f[i:i + 8])), 2) for i in range(0, len(f), 8))
        return None

    @staticmethod
    def _ws2812_leds(frame: bytes) -> list:
        return [f"#{frame[i + 1]:02x}{frame[i]:02x}{frame[i + 2]:02x}" for i in range(0, len(frame) - 2, 3)]

    def _expect(self, e: dict, mark: int, tmark: int):
        """Returns (found, detail) for an expectation over output since the step started."""
        if "uart" in e:
            rx = re.compile(e["uart"])
            for i, (at, line) in enumerate(self.uart[mark:], mark + 1):
                if rx.search(line):
                    self._uart_at = i
                    return True, {"at_s": round(at, 3), "line": line, **({"t": at} if i - 1 in getattr(self, "_timed", ()) else {})}
            return False, None
        if "i2c" in e:
            spec = e["i2c"]
            srv = self.parts[spec["device"]]
            want = "W %02X " % srv.address + " ".join(f"{b:02X}" for b in spec["write"])
            for at, line in srv.trace if spec.get("any_time", True) else srv.trace[tmark:]:
                if line == want or line.startswith(want + " "):
                    return True, {"at_s": at, "line": line}
            return False, None
        if "display" in e:
            want = e["display"]
            m = self.models[want["device"]]
            lit = m.lit(want.get("region"))
            lo, hi = want.get("lit", {}).get("min", 0), want.get("lit", {}).get("max", float("inf"))
            ok = (("powered" not in want or m.on == want["powered"]) and lo <= lit <= hi
                  and ("sha256" not in want or m.bitmap_sha256() == want["sha256"])
                  and ("text" not in want or (hasattr(m, "text") and re.search(want["text"], m.text()) is not None))
                  and ("backlight" not in want or getattr(m, "backlight", None) == want["backlight"]))
            if ok and ("text" in want or "backlight" in want):
                return True, {"at_s": round(self.vt, 3), "line": f"{want['device']}: {m.text()!r}"}
            return (True, {"at_s": round(self.vt, 3), "line": f"{want['device']}: {lit} lit pixels"}) if ok else (False, None)
        if "motor" in e:
            want, name = e["motor"], e["motor"]["device"]
            with self.parts[name].lock:
                s = self.models[name].motor_state()
            lo, hi = want.get("rpm", [float("-inf"), float("inf")])
            if lo <= s["rpm"] <= hi and want.get("mode", s["mode"]) == s["mode"]:
                return True, {"at_s": round(self.vt, 3), "line": f"{name}: {s['rpm']} rpm, {s['mode']}"}
            return False, None
        if "spi" in e:
            spec = e["spi"]
            want = "T " + " ".join(f"{b:02X}" for b in spec["write"])
            part = self.parts[spec["device"]]
            for at, line in part.trace if spec.get("any_time", True) else part.trace[tmark:]:
                if line == want or line.startswith(want + " "):
                    return True, {"at_s": at, "line": line}
            return False, None
        if "pwm" in e:
            m = self._pwm(e["pwm"]["pin"])
            if m:
                duty, hz = m
                lo, hi = e["pwm"].get("duty", [0, 100])
                flo, fhi = e["pwm"].get("hz", [0, float("inf")])
                if lo - 1e-9 <= duty <= hi + 1e-9 and flo <= hz <= fhi:
                    return True, {"at_s": round(self.vt, 3), "line": f"{e['pwm']['pin']} {duty:.1f} % {hz:.1f} Hz"}
            return False, None
        if "dac" in e:
            d = e["dac"]
            m = self._dac(d["pin"])
            if m:
                ok = all(d[key][0] - 1e-9 <= v <= d[key][1] + 1e-9
                         for key, v in zip(("mv", "min", "max"), m) if key in d)
                if ok:
                    return True, {"at_s": round(self.vt, 3), "line": f"{d['pin']} {m[0]} mV (min {m[1]}, max {m[2]})"}
            return False, None
        if "ws2812" in e:
            w = e["ws2812"]
            f = self._ws2812(w["pin"])
            if f is not None:
                leds = self._ws2812_leds(f)
                if leds == [c.lower() for c in w["leds"]]:
                    return True, {"at_s": round(self.vt, 3), "line": f"{w['pin']} " + " ".join(leds)}
            return False, None
        if "pin" in e:
            want = e["pin"]
            name = want["name"]
            since = self._pin_since   # by time, not by list position: QEMU may stop a few ms after a
            if "level" in want and not e.get("new", False):
                was = next((level for pin, level, at, _ in reversed(self.pin_events[self._pins_from:]) if pin == name and at < since - 1e-9), None)
                if was == want["level"]:
                    return True, {"at_s": round(self._start, 3), "line": f"{name} = {was}", "t": self._start}
            for pin, level, at, prev in self.pin_events:   # slice end, and outputs from then belong later
                if pin != name or at < since - 1e-9:
                    continue
                if "level" in want and level == want["level"]:
                    return True, {"at_s": round(at, 3), "line": f"{name} = {level}", "t": at}
                edge = want.get("edge")
                if edge and prev is not None and prev != level and (
                        edge == "any" or (edge == "rising") == (level == 1)):
                    return True, {"at_s": round(at, 3), "line": f"{name} {'rising' if level else 'falling'}", "t": at}
            return False, None
        if "http" in e:
            want = e["http"]
            for q in self.services["http"].requests[mark:]:
                if ((not want.get("method") or q["method"] == want["method"])
                        and re.search(want.get("path", ""), q["path"]) and re.search(want.get("body", ""), q["body"])):
                    return True, {"at_s": q["at_s"], "line": f"{q['method']} {q['path']} -> {q['status']}"}
            return False, None
        if "mqtt" in e:
            want = e["mqtt"]
            for m in self.services["mqtt"].messages[mark:]:
                if topic_matches(want["topic"], m["topic"]) and re.search(want.get("payload", ""), m["payload"]):
                    return True, {"at_s": m["at_s"], "line": f"{m['topic']} {m['payload']}"}
            return False, None
        if "can" in e:
            want = e["can"]
            for f in self.services["can"].frames[mark:]:
                if f["dir"] == "rx" and f["id"] == want["id"] and f["ext"] == want.get("ext", f["ext"]) \
                        and f["data"][:len(want.get("data", []))] == want.get("data", []):
                    return True, {"at_s": f["at_s"], "line": f"{f['id']:x} " + " ".join(f"{b:02x}" for b in f["data"])}
            return False, None
        if "lora" in e:
            want = e["lora"]
            for p in self.services["lora"].received()[mark:]:
                if re.search(want.get("data", ""), p["data"]) and p["hex"].startswith(want.get("hex", "").lower()):
                    return True, {"at_s": p["at_s"], "line": f"{p['data']!r} {p['air_ms']} ms SF{p['sf']} {p['power_dbm']} dBm"}
            return False, None
        if "file" in e:
            want = e["file"]
            with self.parts[want["device"]].lock:
                data = self.models[want["device"]].read_file(want["path"])
            if want.get("missing"):
                ok = data is None
            else:
                ok = data is not None and re.search(want.get("contains", ""), data.decode(errors="replace")) is not None
            return (True, {"at_s": round(self.vt, 3), "line": f"{want['path']}: " + ("missing" if data is None
                    else f"{len(data)} bytes")}) if ok else (False, None)
        if "gps" in e:
            for ev in self.services["gps"].events[mark:]:
                if ev["kind"] == "rx" and re.search(e["gps"]["received"], ev["text"]):
                    return True, {"at_s": ev["at_s"], "line": ev["text"]}
            return False, None
        if "modem" in e:   # sent: a command line from the firmware; urc / net: what the modem reported or did
            want = e["modem"]
            for ev in self.services["modem"].events[mark:]:
                for key, kind in (("sent", "cmd"), ("urc", "urc"), ("net", "net")):
                    if key in want and ev["kind"] == kind and re.search(want[key], ev["text"]):
                        return True, {"at_s": ev["at_s"], "line": ev["text"]}
            return False, None
        if "modbus" in e:
            want = e["modbus"]
            for ev in self.services["modbus"].events[mark:]:
                if ev.get("device") != want["device"]:
                    continue
                if (("read" in want and ev["kind"] == "read" and ev["table"] == want["read"])
                        or ("write" in want and ev["kind"] == "write" and ev["table"] == want["write"])
                        or ("exception" in want and ev["kind"] == "exception" and ev["code"] == want["exception"])) \
                        and want.get("addr", ev.get("addr")) == ev.get("addr") \
                        and ("value" not in want or (ev.get("values") or [None])[0] == want["value"]):
                    return True, {"at_s": ev["at_s"], "line": " ".join(f"{k}={v}" for k, v in ev.items() if k != "at_s")}
            return False, None
        if "ble" in e:
            want = e["ble"]
            for ev in self.services["ble"].events[mark:]:
                k = ev["kind"]
                if ("advertising" in want and k == "advertising" and re.search(want["advertising"], ev["name"])) \
                        or ("ready" in want and k == "ready") or ("disconnected" in want and k == "disconnected") \
                        or ("refused" in want and k == "refused") \
                        or ("notify" in want and k == "notify" and re.search(want["notify"], ev["data"])
                            and want.get("char", ev["char"]) == ev["char"]):
                    return True, {"at_s": ev["at_s"], "line": f"{k} " + str({x: y for x, y in ev.items() if x not in ("at_s", "kind")})}
            return False, None
        if "espnow" in e:
            want = e["espnow"]
            for p in self.services["espnow"].packets[mark:]:
                if (not want.get("to") or p["to"] == want["to"].lower()) and re.search(want.get("data", ""), p["data"]):
                    return True, {"at_s": p["at_s"], "line": f"{p['to']} {p['data']}" + (" (acked)" if p["acked"] else "")}
            return False, None
        raise ValueError(f"unknown expectation: {e}")

    def timing_notes(self) -> list:
        """What the app does too early, with board.timing: warn (model.too_early)."""
        models = getattr(self, "models", {})
        early = [n for n in self.setup_notes() if "after the start of a conversion" in n] if any(getattr(m, "warn", False) for m in models.values()) else []   # the engine plays this part
        return [f"{k} {text}" for k, m in models.items() for text, _ in list(getattr(m, "told", {}).values())] + early

    def setup_notes(self) -> list:
        """What the last transfers of a bus found wrong in the chip's setup: "i2c0: no pin carries SCL"."""
        faults = getattr(getattr(self, "engine", None), "setup_faults", lambda: [])()
        return [f"{bus}: {setup_note(lacks)}" for bus, lacks in faults if lacks != "MISO"]   # a write-only part needs no MISO

    def _hint(self, e: dict) -> str:
        setup = "; ".join(self.setup_notes())
        return "; ".join([self._hint_of(e), *([f"chip setup: {setup}"] if setup else []), *([f"before the power cut: {'; '.join(notes)}"] if (notes := getattr(self, "cut_notes", [])) else []), *self.clock_notes(), *self.unanswered(), *self.unselected(), *self.silent_parts(), *self.restarts(), *([self.radio] if getattr(self, "radio", "") else [])])

    def unanswered(self) -> list:
        """The I2C addresses that the firmware asked and no part has: "i2c0: nobody answers at 0x76 ..."."""
        out = []
        by_hand = {w.name: w.nobody for w in getattr(self, "i2c_wires", []) if w.nobody}
        for bus, asked in {**getattr(getattr(self, "engine", None), "i2c_nobody", dict)(), **by_hand}.items():
            if len(asked) > SCANNED:
                out.append(f"the firmware asked {len(asked)} addresses on {bus} without an answer, as a bus scan does")
            else:
                out.append(f"nobody answers on {bus} at {', '.join(f'0x{a:02X}' for a in asked)}, which the firmware asks: is a part missing under board: parts, or on another bus or address?")
        return out

    def unselected(self) -> list:
        """SPI bytes that no part got: "spi1: the firmware talks with PA4 low and no part is there ..."."""
        sent = getattr(getattr(self, "engine", None), "spi_nobody", dict)()
        board = getattr(self, "board", {})
        return spi_notes(sent, board_pins(board), {p["bus"] for p in board.get("parts", ())})

    def silent_parts(self) -> list:
        """Parts on a bus that the firmware never talked to: another address, bus or chip select, or it did not get that far."""
        out = []
        for n, p in getattr(self, "parts", {}).items():
            if getattr(p, "trace", None) or getattr(p, "addressed", False) or hasattr(p, "entry") or not (hasattr(p, "address") or hasattr(p, "cs")):
                continue
            if hasattr(p, "cs"):
                out.append(f"nothing was sent to {n}, whose chip select is on {p.cs}: does the firmware use " + ("other pins, or a chip select on another one (what it reads without an answer means nothing)?"
                           if getattr(p, "on_wires", False) else "another chip select or SPI unit, or drive the wires itself (software SPI: bus: spi with pins: {sck, mosi, miso})?"))
                continue
            other = [f"0x{a:02X}" for a in getattr(p.model, "addresses", []) if a != p.address]
            out.append(f"nothing was sent to {n} at 0x{p.address:02X}: does the firmware use another address" +
                       (f" (the part can also have {', '.join(other[:7])})" if other else "") + (" or other pins?" if getattr(p, "wires", None) else
                                                                                                  " or another bus, or drive the wires itself (software I2C: bus: i2c with pins: {sda, scl})?"))
        return out + [f"{k} {m.early}" for k, m in getattr(self, "models", {}).items() if getattr(m, "early", "")]

    def restarts(self) -> list:
        """An ESP32 that stopped itself: its ROM tells every start."""
        starts = sum(line.startswith("rst:0x") for _, line in getattr(self, "uart", []))
        why = next((line for _, line in getattr(self, "uart", []) if re.search(r"ESP_ERROR_CHECK failed|Guru Meditation|assert failed|abort\(\) was called", line)), "")
        return [f"the firmware stopped itself: {why.strip()!r}" + (f", and the chip started {starts} times" if starts > 1 else "")] if why else []

    def clock_notes(self) -> list:
        """How the firmware clocks a bus that a part does not take: an SPI mode, a rate."""
        parts = [p for srv in getattr(self, "spi_buses", {}).values() for p in srv.by_cs.values()]
        return [f"{p.name} takes SPI mode {' or '.join(map(str, p.model.SPI_MODES))}, the firmware clocks it in mode {p.wrong_mode}"
                for p in parts if p.wrong_mode is not None] + \
               [f"{p.name} takes an SPI clock of {p.model.spi_max_hz / 1e6:g} MHz at most, the firmware clocks it at {p.too_fast / 1e6:g} MHz"
                for p in parts if p.too_fast] + \
               [w for w in [self.flash.note(self.vt) if getattr(self, "flash", None) else ""] if w] + \
               [f"{n} takes an I2C clock of {p.model.i2c_max_hz / 1e3:g} kHz at most, the firmware clocks it at {p.too_fast / 1e3:.0f} kHz"
                for n, p in getattr(self, "parts", {}).items() if getattr(p, "top_hz", 0) and p.too_fast and hasattr(p.model, "i2c_max_hz")]

    def _hint_of(self, e: dict) -> str:
        fatal = [l for _, l in self.uart if l.startswith("[F]")]
        if fatal:
            return f"the firmware stopped with a fatal error: {fatal[-1]}"
        if "uart" in e:
            if not self.uart:
                state = getattr(self, "_outside", {}).get("USB", ("", "plugged"))[1]
                if state != "plugged":
                    return "no output on usb: " + ("the cable is unplugged" if state == "unplugged" else "no program has the port open") + ", so nobody fetches what the chip sends"
                return f"no output on {self.board['uart']}: the firmware did not start, or it logs on another UART"
            last = self.uart[-1][1]
            near = nearest(e["uart"], [x for _, x in self.uart])
            before = [at for at, x in self.uart[:getattr(self, "_uart_mark", 0)] if re.search(e["uart"], x)]
            if before and not e.get("absent"):
                return (f"the line came at {before[-1]:.3f} s, before this step began: a step looks at lines after the step before it. "
                        f"Put it earlier, or say new: false; last line: {last!r}")
            return f"pattern '{e['uart']}' not seen; " + (f"nearest line: {near!r}; " if near not in ("", last) else "") + f"last line: {last!r}"
        if "pwm" in e:
            m = self._pwm(e["pwm"]["pin"])
            if not m:
                return (f"no full PWM period on {e['pwm']['pin']} since the step began (no output, a constant level, or no "
                        "timer output on this pin; Renode before 1.17 does not route STM32F4 timer channels to pins)")
            return f"measured {m[0]:.1f} % at {m[1]:.1f} Hz on {e['pwm']['pin']}"
        if "dac" in e:
            m = self._dac(e["dac"]["pin"])
            if not m:
                return f"no DAC output on {e['dac']['pin']} (GPIO25 / GPIO26 of a qemu esp32 board, PA2 of a SAM D21, written by the firmware)"
            return f"{e['dac']['pin']}: last {m[0]} mV, min {m[1]}, max {m[2]} since the step began"
        if "ws2812" in e:
            w = e["ws2812"]
            f = self._ws2812(w["pin"])
            if f is None:
                return (f"no complete WS2812 frame on {w['pin']} since the step began (no RMT output on this pin, or "
                        "the line did not stay low 50 us after the last bit)")
            return f"last frame on {w['pin']}: " + " ".join(self._ws2812_leds(f))
        if "pin" in e:
            name = e["pin"]["name"]
            seen = [(lv, at) for pin, lv, at, _ in self.pin_events if pin == name]
            if not seen:
                return f"the firmware never drove {name} (not an output, or another pin in the firmware)"
            return f"{name} changes: " + ", ".join(f"{lv} at {at:g} s" for lv, at in seen[-6:])
        if "http" in e:
            reqs = self.services["http"].requests
            if not reqs:
                return "no request reached the HTTP stub (the device must use 10.0.2.100:80; is the network up?)"
            return "requests seen: " + "; ".join(f"{q['method']} {q['path']} -> {q['status']}" for q in reqs[-5:])
        if "mqtt" in e:
            b = self.services["mqtt"]
            if not b.messages:
                return f"no client published (clients connected: {len(b.clients)}; broker at 10.0.2.100:1883)"
            return "messages seen: " + "; ".join(f"{m['topic']}={m['payload']}" for m in b.messages[-5:])
        if "ble" in e:
            evs = self.services["ble"].events
            if not evs:
                return ("the BLE controller saw no advertising (did the firmware start NimBLE over UART1? sdkconfig: "
                        "CONFIG_BT_CONTROLLER_DISABLED, CONFIG_BT_NIMBLE_TRANSPORT_UART, port 1)")
            return "BLE events: " + "; ".join(f"{v['kind']} {v.get('name', v.get('data', ''))}".strip() for v in evs[-6:])
        if "can" in e:
            fr = [f for f in self.services["can"].frames if f["dir"] == "rx"]
            if not fr:
                return ("no CAN frame from the device (" + ("bridge connected" if self.services["can"].sock else
                        "the CAN bridge never connected") + ")")
            return "frames from the device: " + "; ".join(f"{f['id']:x} " + " ".join(f"{b:02x}" for b in f["data"])
                                                          for f in fr[-6:])
        if "file" in e:
            want = e["file"]
            with self.parts[want["device"]].lock:
                data = self.models[want["device"]].read_file(want["path"])
            if data is None:
                return f"{want['path']} is not on {want['device']} (8.3 names; did the firmware close or sync it?)"
            text = data.decode(errors="replace")
            return f"{want['path']}: {len(data)} bytes, ends {text[-80:]!r}"
        if "modem" in e:
            evs = self.services["modem"].events
            cmds = [ev["text"] for ev in evs if ev["kind"] == "cmd"]
            notes = [ev["text"] for ev in evs if ev["kind"] == "note"]
            return ((f"no AT command reached the modem on UART{self.services['modem'].uart}" if not cmds
                     else "last commands: " + "; ".join(cmds[-6:])) + ("; " + "; ".join(notes[-3:]) if notes else ""))
        if "gps" in e:
            rx = [ev["text"] for ev in self.services["gps"].events if ev["kind"] == "rx"]
            return ("nothing from the firmware reached the GPS on UART" + str(self.services["gps"].uart)
                    if not rx else "lines from the firmware: " + "; ".join(rx[-5:]))
        if "modbus" in e:
            evs = self.services["modbus"].events
            if not evs:
                return (f"no Modbus request reached the devices on UART{self.services['modbus'].uart} (right UART "
                        "and baud? frames with a bad CRC are listed as kind=crc)")
            return "Modbus: " + "; ".join(" ".join(f"{k}={v}" for k, v in ev.items() if k != "at_s") for ev in evs[-5:])
        if "lora" in e:
            log = [p for p in self.services["lora"].log() if p["dir"] != "tx"]
            if not log:
                return "no packet from the radio"
            return "from the radio: " + "; ".join(p.get("text") or f"{p['data']!r}" + (f" lost: {p['lost']}" if "lost" in p else "") for p in log[-4:])
        if "espnow" in e:
            n = self.services["espnow"]
            if not n.packets:
                return ("no ESP-NOW packet from the device" + ("" if n.device else
                        " (it never started ESP-NOW: no hello on 10.0.2.100:7700)"))
            return "packets seen: " + "; ".join(f"{p['to']}={p['data']}" for p in n.packets[-5:])
        if "display" in e:
            want, m = e["display"], self.models[e["display"]["device"]]
            shown = f"{'on' if m.on else 'off'}, {m.lit(want.get('region'))} lit pixels"
            if hasattr(m, "text"):
                shown = f"{'on' if m.on else 'off'}, backlight {'on' if m.backlight else 'off'}, text {m.text()!r}"
            if "sha256" in want and m.bitmap_sha256() != want["sha256"]:
                shown += f", picture sha256 {m.bitmap_sha256()[:16]}... (wanted {want['sha256'][:16]}...)"
            return f"{want['device']} shows: {shown}; the firmware may not have written it yet, or wrote another picture"
        if "motor" in e:
            s = self.models[e["motor"]["device"]].motor_state()
            return f"{e['motor']['device']}: {s['rpm']} rpm, {s['mode']}, {s['amps']} A, fault register {s['fault']:#04x}"
        if "spi" in e:
            part = self.parts[e["spi"]["device"]]
            cycles = [l.split(" > ")[0][2:] for _, l in part.trace]
            if not cycles:
                return (f"no chip-select cycle on {part.cs} reached {part.name} (the firmware never pulled "
                        f"{part.cs} low, or it drives another pin)")
            return "cycles seen (MOSI): " + "; ".join(sorted(set(cycles))[:8])
        if "i2c" in e:
            srv = self.parts[e["i2c"]["device"]]
            writes = sorted({l for _, l in srv.trace if l.startswith("W ")})
            return "writes seen: " + ("; ".join(writes) if writes else "none (the firmware never wrote to this device)")
        return ""
