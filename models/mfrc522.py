# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""MFRC522 behaviour (NXP data sheet rev. 3.9) with one ISO/IEC 14443 type A card in its field.

SPI (8.1.2.3): the address byte is R/W, A5..A0, 0; a read takes one address byte per answer, a write goes on into the
same register. Transceive (10.3.1.8) starts with BitFramingReg.StartSend, sends the FIFO and puts the answer there; it
does not end by itself. Nothing answers unless the antenna driver is on, the receiver is on (CommandReg.RcvOff is 1
after a reset), and the modulation is 100 % ASK (TxASKReg.Force100ASK), which type A needs (8.2.1). TxCRCEn adds the
CRC, CalcCRC works on the FIFO at once. Timer unit (8.5): with TAuto it starts at the end of a transmission and stops at
the answer's 5th bit; TimerIRq is what tells that no card answered. TPrescalEven is in DemodReg (1 bit: 9.3.2.10).

The card: 4 UID bytes are a MIFARE Classic 1K (ATQA 0004h, SAK 08h), 7 bytes an NTAG21x (ATQA 0044h, SAK 00h, two
cascade levels). States IDLE, READY1/2, ACTIVE and HALT; anything unexpected sends it back to where it waited, without
an answer. A frame is a start bit, 9 bits per byte (7 for a short frame) and the end; the answer begins n*128+84 (last
bit 1) or n*128+20 (last bit 0) carrier cycles after the last bit, n = 9.

Strict only: for 1024 oscillator cycles after a start or SoftReset (8.8.2; for SoftReset the data sheet gives no
number) PowerDown reads 1 and writes are lost; and a card needs 5 ms of field before its first request
(ISO/IEC 14443-3; the NTAG21x data sheet has no figure).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora.model import RegisterDevice  # noqa: E402

COMMAND, COM_IRQ, DIV_IRQ, ERROR, STATUS1, FIFO_DATA, FIFO_LEVEL, WATER = 0x01, 0x04, 0x05, 0x06, 0x07, 0x09, 0x0A, 0x0B
CONTROL, BIT_FRAMING, COLL, MODE, TX_MODE, TX_CONTROL, TX_ASK, DEMOD = 0x0C, 0x0D, 0x0E, 0x11, 0x12, 0x14, 0x15, 0x19
CRC_HI, CRC_LO, T_MODE, T_PRESCALER, T_RELOAD, T_COUNTER, VERSION = 0x21, 0x22, 0x2A, 0x2B, 0x2C, 0x2E, 0x37
RESET = {COMMAND: 0x20, 0x02: 0x80, COM_IRQ: 0x14, STATUS1: 0x21, WATER: 0x08, CONTROL: 0x10, COLL: 0x80, MODE: 0x3F,
         TX_CONTROL: 0x80, 0x16: 0x10, 0x17: 0x84, 0x18: 0x84, DEMOD: 0x4D, 0x1C: 0x62, 0x1F: 0xEB, CRC_HI: 0xFF,
         CRC_LO: 0xFF, 0x24: 0x26, 0x26: 0x48, 0x27: 0x88, 0x28: 0x20, 0x29: 0x20, 0x36: 0x40, VERSION: 0x92}
READ_ONLY = {ERROR, STATUS1, 0x08, CRC_HI, CRC_LO, T_COUNTER, T_COUNTER + 1, VERSION, 0x3B}
IDLE, CALC_CRC, NO_CHANGE, TRANSCEIVE, SOFT_RESET = 0x0, 0x3, 0x7, 0xC, 0xF
TX_IRQ, RX_IRQ, IDLE_IRQ, HI_IRQ, LO_IRQ, ERR_IRQ, TIMER_IRQ = 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01
FC = 13.56e6
ETU = 128 / FC          # one bit at 106 kBd
TD = 1024 / 27.12e6     # 8.8.2
FIELD_READY = 0.005


def crc(data: bytes, preset: int = 0x6363) -> bytes:
    """CRC_A (ISO/IEC 14443-3), low byte first."""
    c = preset
    for b in data:
        b ^= c & 0xFF
        b = (b ^ b << 4) & 0xFF
        c = c >> 8 ^ b << 8 ^ b << 3 ^ b >> 4
    return bytes([c & 0xFF, c >> 8])


class Card:
    def __init__(self, uid: bytes, now: float):
        self.uid, self.since, self.waits, self.state = uid, now, "IDLE", "IDLE"
        self.atqa, self.sak = (b"\x04\x00", 0x08) if len(uid) == 4 else (b"\x44\x00", 0x00)
        self.levels = [uid] if len(uid) == 4 else [b"\x88" + uid[:3], uid[3:]]   # 88h: cascade tag

    def hear(self, frame: bytes, bits: int):
        """The answer to a frame whose last byte has `bits` bits, or None."""
        state, self.state = self.state, self.waits
        if bits == 7 and len(frame) == 1:                     # short frame
            if state in ("IDLE", "HALT") and (frame[0] == 0x52 or frame[0] == 0x26 and state == "IDLE"):
                self.state = "READY1"
                return self.atqa
            return None
        if bits != 8:
            return None
        if state.startswith("READY"):
            n = int(state[5])
            part = self.levels[n - 1]
            part += bytes([part[0] ^ part[1] ^ part[2] ^ part[3]])
            sel = 0x91 + 2 * n                                # 93h, 95h
            if frame == bytes([sel, 0x20]):
                self.state = state
                return part
            if frame == (body := bytes([sel, 0x70]) + part) + crc(body):
                last = n == len(self.levels)
                self.state = "ACTIVE" if last else f"READY{n + 1}"
                sak = bytes([self.sak if last else 0x04])     # bit 3: the UID is not complete
                return sak + crc(sak)
        elif state == "ACTIVE" and frame == b"\x50\x00" + crc(b"\x50\x00"):
            self.state = self.waits = "HALT"
        return None


class Mfrc522(RegisterDevice):
    DEFAULTS = {"card": ""}

    def __init__(self, spec: dict):
        self.card = None
        super().__init__(spec)

    def on_reset(self):
        self.soft_reset()

    def soft_reset(self):
        self.regs = bytearray(64)
        for a, v in RESET.items():
            self.regs[a] = v
        self.fifo, self.answer = bytearray(), None      # answer: (its 5th bit, its end, bytes) of a running Transceive
        self.tx_end = None                              # end of the transmission under way
        self.timer = None                               # (start, seconds per count, reload) of the running timer
        self.counter = 0
        self.busy_until = self.now + TD
        self.field_changed(False)

    # --- the card and the field ---
    def on_input(self, name: str, value):
        self.settle()
        uid = bytes.fromhex(value)
        self.card = Card(uid, self.now) if uid else None
        if self.answer and self.now < self.answer[1]:   # taken away or changed in the middle of its answer
            self.answer = None

    def field_changed(self, on: bool):
        self.field, self.field_since = on, self.now
        if self.card:                                   # a card lives on the field alone: it starts anew
            self.card = Card(self.card.uid, self.now)

    # --- time ---
    def timer_period(self) -> float:
        even = 2 if self.regs[DEMOD] & 0x10 else 1
        return (((self.regs[T_MODE] & 0x0F) << 8 | self.regs[T_PRESCALER]) * 2 + even) / FC

    def start_timer(self, at: float):
        self.timer = (at, self.timer_period(), self.regs[T_RELOAD] << 8 | self.regs[T_RELOAD + 1])

    def run_timer(self, until: float):
        while self.timer:
            start, period, reload = self.timer
            end = start + period * (reload + 1)         # equation 5
            if until < end:
                self.counter = reload - max(0, int((until - start) / period))
                return
            self.counter = 0
            self.regs[COM_IRQ] |= TIMER_IRQ
            self.timer = (end, period, reload) if self.regs[T_MODE] & 0x10 else None

    def settle(self):
        """Everything that happened up to now, in its order."""
        if self.tx_end is not None and self.now >= self.tx_end:
            at, self.tx_end = self.tx_end, None
            self.run_timer(at)
            self.regs[COM_IRQ] |= TX_IRQ
            if self.regs[T_MODE] & 0x80:
                self.start_timer(at)
        if self.answer and self.now >= self.answer[0] and self.regs[T_MODE] & 0x80:
            self.run_timer(self.answer[0])
            self.timer = None
        if self.answer and self.now >= self.answer[1]:
            data, self.answer = self.answer[2], None
            for b in data:
                self.push(b)
            self.regs[COM_IRQ] |= RX_IRQ
            self.regs[CONTROL] &= ~0x07                 # RxLastBits: whole bytes
        self.run_timer(self.now)

    # --- FIFO ---
    def push(self, b: int):
        if len(self.fifo) >= 64:
            self.regs[ERROR] |= 0x10                    # BufferOvfl
            self.regs[COM_IRQ] |= ERR_IRQ
            return
        self.fifo.append(b)
        self.alerts()

    def alerts(self) -> int:
        level = self.regs[WATER] & 0x3F
        hi, lo = 64 - len(self.fifo) <= level, len(self.fifo) <= level
        self.regs[COM_IRQ] |= (HI_IRQ if hi else 0) | (LO_IRQ if lo else 0)
        return hi << 1 | lo

    # --- commands ---
    def command(self, value: int):
        cmd = value & 0x0F
        self.regs[COMMAND] = self.regs[COMMAND] & 0x0F | value & 0x30
        if cmd == NO_CHANGE:
            return
        self.answer = self.tx_end = None                # any command ends the running one
        if cmd == SOFT_RESET:
            return self.soft_reset()
        self.regs[ERROR] = 0
        self.regs[COMMAND] = value & 0x30 | (cmd if cmd in (CALC_CRC, TRANSCEIVE) else IDLE)
        if cmd == CALC_CRC:
            self.crc_value = (0x0000, 0x6363, 0xA671, 0xFFFF)[self.regs[MODE] & 3]
            self.feed_crc()
        elif cmd not in (IDLE, TRANSCEIVE):             # not modelled, or unknown: ends at once
            self.regs[COM_IRQ] |= IDLE_IRQ

    def feed_crc(self):
        got = crc(bytes(self.fifo), self.crc_value)
        self.crc_value = got[1] << 8 | got[0]
        self.fifo.clear()
        self.regs[CRC_LO], self.regs[CRC_HI] = got
        self.regs[DIV_IRQ] |= 0x04
        self.alerts()

    def send(self):
        frame, bits = bytes(self.fifo), self.regs[BIT_FRAMING] & 7 or 8
        self.fifo.clear()
        self.alerts()
        if not frame:
            return
        if self.regs[TX_MODE] & 0x80:
            frame += crc(frame)
        n = 9 * (len(frame) - 1) + (bits if bits < 8 else 9)     # a cut byte has no parity bit
        last_bit = self.now + (1 + n) * ETU
        self.tx_end = last_bit + 2 * ETU
        self.answer = None
        heard = self.field and self.regs[TX_ASK] & 0x40 and not self.regs[TX_MODE] & 0x70
        if not (self.card and heard) or self.strict and self.now < max(self.card.since, self.field_since) + FIELD_READY:
            return
        got = self.card.hear(frame, bits)
        if got is None or self.regs[COMMAND] & 0x30:             # receiver off
            return
        one = bin(frame[-1]).count("1") & 1 == 0 if bits == 8 else frame[-1] >> bits - 1 & 1   # the last bit: odd parity
        start = last_bit + (9 * 128 + (84 if one else 20)) / FC
        self.answer = (start + 5 * ETU, start + (9 * len(got) + 2) * ETU, got)

    # --- SPI ---
    def spi_select(self):
        self._addr, self._read = None, False

    def spi_exchange(self, b: int) -> int:
        if self._addr is not None and not self._read:
            self.write(self._addr, b)
            return 0xFF
        out = 0xFF if self._addr is None else self.read(self._addr)
        self._addr, self._read = b >> 1 & 0x3F, bool(b & 0x80)
        return out

    def starting(self) -> bool:
        return self.strict and self.now < self.busy_until

    def read(self, a: int) -> int:
        self.settle()
        r = self.regs
        if a == COMMAND:
            return r[a] | (0x10 if self.starting() else 0)
        if a == FIFO_DATA:
            b = self.fifo.pop(0) if self.fifo else 0
            self.alerts()
            return b
        if a == FIFO_LEVEL:
            return len(self.fifo)
        if a == STATUS1:
            irq = r[COM_IRQ] & r[0x02] & 0x7F or r[DIV_IRQ] & r[0x03] & 0x14
            return 0x20 | (0x10 if irq else 0) | (0x08 if self.timer else 0) | self.alerts()
        if a in (T_COUNTER, T_COUNTER + 1):
            return self.counter >> (8 if a == T_COUNTER else 0) & 0xFF
        return r[a]

    def write(self, a: int, v: int):
        self.settle()
        r = self.regs
        if self.starting() or a in READ_ONLY:
            return
        if a == COMMAND:
            self.command(v)
        elif a in (COM_IRQ, DIV_IRQ):                   # Set1/Set2: marks set or clear
            r[a] = (r[a] | v if v & 0x80 else r[a] & ~v) & 0x7F
        elif a == FIFO_DATA:
            if self.tx_end is not None or self.answer:  # between the last bit sent and the last bit received
                r[ERROR] |= 0x80
                r[COM_IRQ] |= ERR_IRQ
            self.push(v)
            if r[COMMAND] & 0x0F == CALC_CRC:
                self.feed_crc()
        elif a == FIFO_LEVEL:
            if v & 0x80:
                self.fifo.clear()
                r[ERROR] &= ~0x10
                self.alerts()
        elif a == CONTROL:
            if v & 0x80:
                self.timer = None
            elif v & 0x40:
                self.start_timer(self.now)
        elif a == BIT_FRAMING:
            r[a] = v & 0x77
            if v & 0x80 and r[COMMAND] & 0x0F == TRANSCEIVE:
                self.send()
        elif a == COLL:
            r[a] = r[a] & 0x7F | v & 0x80
        else:
            r[a] = v
            if a == TX_CONTROL and bool(v & 3) != self.field:
                self.field_changed(bool(v & 3))
