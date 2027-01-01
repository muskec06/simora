# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""SX1262 LoRa radio: Semtech data sheet DS.SX1261-2.W.APP Rev. 1.2; section and table numbers below are its own.

Time runs in update(): the events that ended up to now happen in order (a transmission ends, a header arrives, a timeout). Packets come from the air
(simora/services/lora.py): attach_air() gives the model its other end; receive() is told of a packet when it starts."""
from simora.model import RegisterDevice
from simora.services.lora import air_symbols, symbol_s

SLEEP, STBY_RC, STBY_XOSC, FS, RX, TX = 0, 2, 3, 4, 5, 6      # table 13-76, chip mode
NAMES = {SLEEP: "sleep", STBY_RC: "standby", STBY_XOSC: "standby (XOSC)", FS: "FS", RX: "RX", TX: "TX"}
DATA, FAULTY, FAILED, TX_DONE_STATUS = 2, 4, 5, 6             # table 13-76, command status
TXDONE, RXDONE, PREAMBLE, HEADER, HEADER_ERR, CRC_ERR, CADDONE, CADDET, TIMEOUT = 1, 2, 4, 0x10, 0x20, 0x40, 0x80, 0x100, 0x200   # table 13-29
XOSC_ERR = 0x20                                               # table 13-85
STEP_S = 15.625e-6                                            # one step of a timeout
SWITCH = {(STBY_RC, STBY_XOSC): 31e-6, (STBY_RC, FS): 50e-6, (STBY_RC, RX): 83e-6, (STBY_RC, TX): 126e-6, (STBY_XOSC, FS): 40e-6, (STBY_XOSC, TX): 105e-6,
          (STBY_XOSC, RX): 62e-6, (FS, RX): 41e-6, (FS, TX): 76e-6, (RX, FS): 15e-6, (RX, TX): 92e-6}   # table 8-2
WAKE_COLD_S, WAKE_WARM_S, CALIBRATE_S = 3500e-6, 340e-6, 3500e-6   # table 8-2; 9.2: all blocks take 3.5 ms
RAMP_S = [t * 1e-6 for t in (10, 20, 40, 80, 200, 800, 1700, 3400)]   # table 13-41
BANDWIDTH = {0: 7812.5, 8: 10416.7, 1: 15625.0, 9: 20833.3, 2: 31250.0, 10: 41666.7, 3: 62500.0, 4: 125000.0, 5: 250000.0, 6: 500000.0}   # table 13-48
REGISTERS = {0x0736: 0x0D, 0x0740: 0x14, 0x0741: 0x24, 0x0889: 0x01, 0x08AC: 0x94, 0x08D8: 0xC8, 0x08E7: 0x18, 0x0911: 0x05, 0x0912: 0x05, 0x0920: 0x01}   # table 12-1
REGISTERS |= {0x0320 + i: b for i, b in enumerate(b"SX1261 V2D 2D02\0")}   # not in the data sheet: an SX1262 names itself so there, and RadioLib asks it
# opcode -> parameter bytes a command needs (chapter 13)
WRITES = {0x84: 1, 0x80: 1, 0xC1: 0, 0x83: 3, 0x82: 3, 0x9F: 1, 0x94: 6, 0xC5: 0, 0xD1: 0, 0xD2: 0, 0x96: 1, 0x89: 1, 0x98: 2, 0x95: 4, 0x93: 1, 0x0D: 3,
          0x0E: 2, 0x08: 8, 0x02: 2, 0x9D: 1, 0x97: 4, 0x86: 4, 0x8A: 1, 0x8E: 2, 0x8B: 4, 0x8C: 6, 0x88: 7, 0x8F: 2, 0xA0: 1, 0x00: 6, 0x07: 2}
READS = (0x1D, 0x1E, 0x12, 0x11, 0xC0, 0x13, 0x14, 0x15, 0x10, 0x17)


class Sx1262(RegisterDevice):
    DEFAULTS = {"packet": "", "rssi_dbm": -80.0, "snr_db": 8.0, "tcxo": 0.0}
    dropped = 0          # commands lost because BUSY was high (the report's timing_violations)
    air = None           # the other end: services/lora.py

    def attach_air(self, air):
        self.air = air

    def on_input(self, name: str, value):
        if name == "packet" and value and self.air:
            i = self.current_inputs()
            self.air.send({"data": value, "rssi_dbm": i["rssi_dbm"], "snr_db": i["snr_db"]})

    def on_reset(self):
        self.configure()
        self.mode, self.cmd_status, self.irq = STBY_RC, 1, 0
        self.busy_until, self.errors = 0.0, XOSC_ERR if self.current_inputs()["tcxo"] else 0   # 13.3.6: raised at POR with a TCXO
        self.ends, self.hearing, self.rx_deadline, self.coming, self.rx_since = None, None, None, None, 0.0
        self.buffer = bytearray(256)
        self.received = (0, 0)
        self.stats = [0, 0, 0]
        self.last = (0, 0, 0)
        self.random = 0x2545F491
        self.set_line("busy", 0)
        self.set_line("dio1", 0)
        self.spi_select()

    def configure(self):
        """What a cold start gives and a sleep without retention loses."""
        self.regs16 = dict(REGISTERS)
        self.packet_type, self.freq, self.modulation, self.packet = 0, 0, None, None
        self.pa, self.power, self.ramp = (0, 0, 1, 1), 14, 0      # 13.4.4: low power PA, +14 dBm
        self.irq_mask, self.dio1_mask = 0, 0
        self.tx_base, self.rx_base, self.fallback = 0, 0, STBY_RC
        self.cad, self.tcxo_delay = (0, 0, 0), None

    # --- settings in plain numbers ---
    @property
    def settings(self) -> dict | None:
        """Modulation and packet settings as the other end compares them; None until they are all there."""
        if self.packet_type != 1 or not self.freq or not self.modulation or not self.packet:
            return None
        sf, bw, cr, ldro = self.modulation
        if bw not in BANDWIDTH or not 5 <= sf <= 12 or not 1 <= cr <= 4:
            return None
        preamble, implicit, length, crc, inverted = self.packet
        return {"frequency_hz": round(self.freq * 32e6 / 2 ** 25), "sf": sf, "bw_hz": BANDWIDTH[bw], "cr": cr + 4, "ldro": bool(ldro), "preamble": preamble,
                "explicit": not implicit, "length": length, "crc": bool(crc), "invert_iq": bool(inverted),
                "sync": self.regs16[0x0740] << 8 | self.regs16[0x0741]}

    def tx_power_dbm(self) -> int | None:
        """None: SetPaConfig chose the SX1261's PA, which this chip does not have (13.1.14)."""
        return self.power if self.pa[2] == 0 else None

    # --- interrupts ---
    def flag(self, bits: int):
        self.irq |= bits & self.irq_mask
        self.show()

    def expect_flag(self, bits: int, at: float):
        """The flag will come then: the engine hears it now and raises DIO1 at that moment."""
        self.coming = (bits, at)
        self.show()

    def show(self):
        """DIO1 as the flags have it, and its next change."""
        level = bool(self.irq & self.dio1_mask)
        self.set_line("dio1", level)
        if self.coming and not level and self.coming[0] & self.irq_mask & self.dio1_mask:
            self.plan_line("dio1", 1, self.coming[1])

    # --- time ---
    def busy(self, seconds: float):
        if self.strict:
            self.busy_until = self.now + seconds
            self.set_line("busy", 1)
            self.plan_line("busy", 0, self.busy_until)

    def update(self):
        """Everything that ended up to now, in order."""
        while True:
            nxt = min((e for e in (self.ends and self.ends[0], self.hearing and self.hearing["next"], self.rx_deadline) if e), default=None)
            if nxt is None or nxt > self.now:
                break
            if self.ends and self.ends[0] == nxt:
                (_, what), self.ends = self.ends, None
                what()
            elif self.hearing and self.hearing["next"] == nxt:
                self.hear()
            else:
                self.rx_deadline = None
                self.enter(STBY_RC)
                self.flag(TIMEOUT)
        if self.busy_until and self.now >= self.busy_until and self.mode != SLEEP:
            self.busy_until = 0.0
            self.set_line("busy", 0)

    def draws(self):
        """A packet's end is known; what comes after it is the fallback mode. The regulator is the LDO: SetRegulatorMode is not modelled."""
        rest = (NAMES[self.fallback], self.ua(NAMES[self.fallback]), None) if self.fallback in NAMES else ("standby", self.ua("standby"), None)
        if self.mode != TX:
            return [(NAMES[self.mode], self.ua(NAMES[self.mode]), None)]
        duty, high, device = self.pa[:3]
        table = self.ua("TX low" if device else "TX high").get(f"{duty},{high}", {})
        ua = next((v for dbm, v in sorted(table.items()) if dbm >= self.power), None)
        return [("TX", ua, max(self.ends[0] - self.now, 0.0) if self.ends else None)] + ([rest] if self.ends else [])

    def tick(self):
        self.update()

    def enter(self, mode: int):
        self.mode, self.ends, self.hearing, self.rx_deadline, self.coming = mode, None, None, None, None
        self.show()

    def oscillator(self, mode: int) -> float | None:
        """Seconds until the 32 MHz clock is there for the mode; None: it does not come (a TCXO that nothing feeds)."""
        if self.mode != STBY_RC:
            return 0.0
        if self.current_inputs()["tcxo"] and self.tcxo_delay is None:
            self.errors |= XOSC_ERR
            return None
        return self.tcxo_delay or 0.0

    def switch(self, mode: int) -> float | None:
        """Goes to the mode; seconds until it is there, None when the chip could not."""
        wait = self.oscillator(mode)
        if wait is None:
            self.cmd_status = FAILED
            return None
        wait += SWITCH.get((self.mode, mode), 0.0)
        self.enter(mode)
        self.busy(max(wait, 1e-6))
        return wait if self.strict else 0.0

    # --- transmit ---
    def transmit(self, timeout: int):
        s = self.settings
        if s is None:
            self.cmd_status = FAILED
            self.log("SetTx without the LoRa packet type, a frequency, modulation and packet parameters")
            return
        wait = self.switch(TX)
        if wait is None:
            self.log("SetTx: the 32 MHz clock did not start: the module's TCXO wants SetDIO3AsTCXOCtrl")
            return
        start = self.now + wait + (RAMP_S[self.ramp] if self.strict else 0.0)
        data = bytes(self.buffer[(self.tx_base + i) & 0xFF] for i in range(s["length"]))
        air_s = air_symbols(s["sf"], s["cr"] - 4, s["preamble"], len(data), s["crc"], s["explicit"], s["ldro"]) * symbol_s(s["sf"], s["bw_hz"])
        end = start + air_s
        if timeout and self.now + timeout * STEP_S < end:
            end = self.now + timeout * STEP_S
            self.ends = (end, lambda: self.sent(TIMEOUT))
            self.expect_flag(TIMEOUT, end)
            self.log(f"a packet of {air_s * 1000:.1f} ms does not fit into the TX timeout of {timeout * STEP_S * 1000:.1f} ms")
            return
        packet = {**s, "data": data, "power_dbm": self.tx_power_dbm(), "start": start, "air_s": air_s}
        self.ends = (end, lambda: self.sent(TXDONE, packet))
        self.expect_flag(TXDONE, end)

    def sent(self, flag: int, packet: dict | None = None):
        self.enter(self.fallback)
        self.cmd_status = TX_DONE_STATUS if packet else self.cmd_status
        self.flag(flag)
        if packet and self.air:
            self.air.from_device(self, packet)

    # --- receive ---
    def listen(self, timeout: int):
        wait = self.switch(RX) if self.settings else None
        if wait is None:
            self.cmd_status = FAILED
            return
        self.rx_since, self.continuous = self.now + wait, timeout == 0xFFFFFF
        if timeout not in (0, 0xFFFFFF):
            self.rx_deadline = self.now + timeout * STEP_S
            self.expect_flag(TIMEOUT, self.rx_deadline)
        if self.air:
            for p in self.air.on_air(self.now):     # its preamble may still run
                self.receive(p)

    def why_not(self, p: dict) -> str:
        """Why this radio does not hear the packet, "" when it does. Both ends must agree on these (6.1)."""
        s = self.settings
        if self.mode != RX or s is None:
            return f"the radio was in {NAMES[self.mode]}"
        if abs(s["frequency_hz"] - p["frequency_hz"]) > p["bw_hz"] / 4:
            return f"the radio listens on {s['frequency_hz'] / 1e6:.3f} MHz"
        for k, label in (("sf", "SF"), ("bw_hz", "a bandwidth (Hz) of "), ("sync", "sync word "), ("invert_iq", "inverted IQ "), ("explicit", "an explicit header ")):
            if s[k] != p[k]:
                return f"the radio is set to {label}{hex(s[k]) if k == 'sync' else s[k]}"
        if len(p["data"]) > s["length"] and s["explicit"]:
            return f"the radio takes at most {s['length']} bytes"
        if self.rx_since > p["start"] + (p["preamble"] - 4) * symbol_s(p["sf"], p["bw_hz"]):
            return "the radio went to RX after the preamble"
        return ""

    def receive(self, p: dict):
        """A packet is on the air: p has the other end's settings, "start" and "air_s"."""
        self.update()
        if self.hearing:
            return
        p["lost"] = self.why_not(p)
        if not p["lost"]:
            t = symbol_s(p["sf"], p["bw_hz"])
            self.hearing = {"p": p, "stage": 0, "next": p["start"] + p["preamble"] * t, "header": p["start"] + (p["preamble"] + 4.25 + 8) * t,
                            "end": p["start"] + p["air_s"]}
            if self.rx_deadline is None or self.rx_deadline > self.hearing["header"]:   # else the timeout comes first
                self.expect_flag(RXDONE, self.hearing["end"])

    def hear(self):
        h = self.hearing
        p = h["p"]
        h["stage"] += 1
        if h["stage"] == 1:
            h["next"] = h["header"]
            self.flag(PREAMBLE)
        elif h["stage"] == 2:                      # the timer stops at the header (13.1.5)
            h["next"], self.rx_deadline = h["end"], None
            self.flag(HEADER)
        else:
            for i, b in enumerate(p["data"]):
                self.buffer[(self.rx_base + i) & 0xFF] = b
            self.received = (len(p["data"]), self.rx_base)
            rssi, snr = p["rssi_dbm"], p["snr_db"]
            self.last = (round(-2 * rssi) & 0xFF, round(4 * snr) & 0xFF, round(-2 * (rssi + min(snr, 0))) & 0xFF)
            self.coming = None
            bad = p["crc"] and p.get("corrupt")
            self.stats[0] += 1
            self.stats[1] += bool(bad)
            self.hearing = None
            if not self.continuous:
                self.enter(self.fallback)
            self.cmd_status = DATA
            p["heard"] = True
            self.flag(RXDONE | (CRC_ERR if bad else 0))

    def scan(self):
        """SetCAD (13.1.8)."""
        wait = self.switch(RX) if self.settings else None
        if wait is None:
            self.cmd_status = FAILED
            return
        s, begin = self.settings, self.now + wait
        end = begin + ((1 << min(self.cad[0], 4)) + 0.5) * symbol_s(s["sf"], s["bw_hz"])   # 6.1.5: half a symbol to think

        def done():
            found = any(p["start"] < end and p["sf"] == s["sf"] and p["bw_hz"] == s["bw_hz"] and abs(p["frequency_hz"] - s["frequency_hz"]) <= p["bw_hz"] / 4
                        for p in (self.air.on_air(begin) if self.air else []))
            self.enter(STBY_RC)
            self.flag(CADDONE | (CADDET if found else 0))
            if found and self.cad[1] == 1:
                self.listen(self.cad[2])
        self.ends = (end, done)
        self.expect_flag(CADDONE, end)

    def log(self, text: str):
        if self.air:
            self.air.note(self.now, text)

    # --- SPI ---
    def spi_select(self):
        self.frame = bytearray()
        self.lost = False

    def status(self) -> int:
        return self.mode << 4 | self.cmd_status << 1

    def spi_exchange(self, byte: int) -> int:
        if not self.frame:
            self.update()
            if self.mode == SLEEP:                 # the falling edge of NSS wakes it; this command is lost
                self.wake()
                self.lost = True
            elif not self.lines_late and self.too_early(self.busy_until, "got a command", "is still busy (its BUSY pin is high) and loses it"):
                self.lost = True
                self.dropped += 1
        self.frame.append(byte)
        if self.lost:
            return 0x00
        op, n = self.frame[0], len(self.frame) - 1
        if op in READS:
            return self.answer(op, n)
        if op == 0x0D and n > 2:                   # registers and buffer take each byte as it comes
            self.regs16[((self.frame[1] << 8 | self.frame[2]) + n - 3) & 0xFFFF] = byte
        elif op == 0x0E and n > 1:
            self.buffer[(self.frame[1] + n - 2) & 0xFF] = byte
        elif op not in (0x0D, 0x0E) and n == WRITES.get(op, -1):
            before = self.status()
            self.command(op, bytes(self.frame[1:]))
            return before
        elif n == 0 and op not in WRITES:
            before = self.status()                  # it cannot know the opcode while it answers its first byte
            self.cmd_status = FAULTY
            return before
        return self.status()

    def spi_deselect(self):
        if self.frame and not self.lost and 0 < len(self.frame) - 1 < WRITES.get(self.frame[0], 0):
            self.cmd_status = FAULTY               # 10.2: parameters are missing

    def wake(self):
        self.mode = STBY_RC
        if not self.warm:
            self.configure()
            self.errors = XOSC_ERR if self.current_inputs()["tcxo"] else 0
        self.busy(WAKE_WARM_S if self.warm else WAKE_COLD_S)
        if not self.strict:
            self.set_line("busy", 0)

    def answer(self, op: int, n: int) -> int:
        """The n-th byte after the opcode; the first one after it (three for ReadRegister, two for ReadBuffer) is the status."""
        if op == 0x1D:
            return self.register((self.frame[1] << 8 | self.frame[2]) + n - 4) if n > 3 else self.status()
        if op == 0x1E:
            return self.buffer[(self.frame[1] + n - 3) & 0xFF] if n > 2 else self.status()
        noise = 2 * 110                             # -110 dBm, a quiet channel
        data = {0x12: self.irq.to_bytes(2, "big"), 0x11: bytes((self.packet_type,)), 0xC0: b"", 0x13: bytes(self.received), 0x14: bytes(self.last),
                0x15: bytes((round(-2 * self.hearing["p"]["rssi_dbm"]) if self.hearing else noise,)),
                0x10: b"".join(min(x, 0xFFFF).to_bytes(2, "big") for x in self.stats), 0x17: self.errors.to_bytes(2, "big")}[op]
        return data[n - 2] if 2 <= n < 2 + len(data) else self.status()

    def register(self, a: int) -> int:
        if 0x0819 <= a <= 0x081C:                   # RandomNumberGen: a new number each time
            self.random ^= self.random << 13 & 0xFFFFFFFF
            self.random ^= self.random >> 17
            self.random ^= self.random << 5 & 0xFFFFFFFF
            return self.random & 0xFF
        return self.regs16.get(a & 0xFFFF, 0)

    def command(self, op: int, p: bytes):
        self.cmd_status = 1
        num = int.from_bytes(p, "big")
        if op == 0x84:
            if self.mode not in (STBY_RC, STBY_XOSC):   # 13.1.1: only from standby
                self.cmd_status = FAILED
                return
            self.enter(SLEEP)
            self.warm = bool(p[0] & 4)
            self.set_line("busy", 1)
        elif op == 0x80:
            if p[0] == 1:
                self.switch(STBY_XOSC)
            else:
                self.enter(STBY_RC)
        elif op == 0xC1:
            self.switch(FS)
        elif op == 0x83:
            self.transmit(num)
        elif op == 0x82:
            self.listen(num)
        elif op == 0xC5:
            self.scan()
        elif op in (0x94, 0xD1, 0xD2):
            self.cmd_status = FAILED
            self.log(f"command {op:02X}h is not modelled")
        elif op == 0x89:
            self.enter(STBY_RC)
            self.busy(CALIBRATE_S + (self.tcxo_delay or 0.0))
        elif op == 0x95:
            self.pa = tuple(p)
            self.regs16[0x08E7] = 0x38 if p[2] == 0 else 0x18   # table 12-1: the current limit follows the PA
        elif op == 0x93:
            self.fallback = {0x40: FS, 0x30: STBY_XOSC}.get(p[0], STBY_RC)
        elif op == 0x08:
            self.irq_mask, self.dio1_mask = p[0] << 8 | p[1], p[2] << 8 | p[3]
            self.show()
        elif op == 0x02:
            self.irq &= ~num
            self.show()
        elif op == 0x97:
            self.tcxo_delay = int.from_bytes(p[1:], "big") * STEP_S
        elif op == 0x86:
            self.freq = num
        elif op == 0x8A:
            self.packet_type = p[0]
        elif op == 0x8E:
            self.power, self.ramp = p[0] - 256 if p[0] > 127 else p[0], p[1] & 7
        elif op == 0x8B:
            self.modulation = tuple(p[:4])
        elif op == 0x8C:
            self.packet = (p[0] << 8 | p[1], p[2], p[3], p[4], p[5])
        elif op == 0x88:
            self.cad = (p[0], p[3], int.from_bytes(p[4:], "big"))
        elif op == 0x8F:
            self.tx_base, self.rx_base = p
        elif op == 0x00:
            self.stats = [0, 0, 0]
        elif op == 0x07:
            self.errors = 0
