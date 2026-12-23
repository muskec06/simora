# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Pin edges decoded for the live session: PWM, WS2812 frames, contact bounce; and its constants."""
import base64
import os

FAULT_STOP = int(os.environ.get("SIMORA_FAULT_STOP", "1000"))   # unmapped accesses before the session stops


SLICE_S = 0.05        # one slice per message batch: 20 batches a second, an input waits at most this long


EDGES_AS_PWM = 8      # more edges than this on a pin in one slice: send its duty and frequency, not each edge


PROTOCOL = 1


def pwm_of(edges: list):
    """(duty %, Hz) from (level, at_s) edges of one pin in time order, from the last full period; or None."""
    rises = [i for i, (lv, _) in enumerate(edges) if lv == 1]
    for a, b in zip(reversed(rises[:-1]), reversed(rises[1:])):
        falls = [at for lv, at in edges[a + 1:b] if lv == 0]
        period = edges[b][1] - edges[a][1]
        if falls and period > 0:
            return round(100.0 * (falls[0] - edges[a][1]) / period, 2), round(1.0 / period, 2)
        break
    return None


def pwm_ended(edges: list, hz: float, vt: float) -> bool:
    """The PWM of these edges stopped before vt (duty 0 or 100 %, or the unit off): no edge for two periods. Its last
    level then holds, and no later edge would say so."""
    return vt - edges[-1][1] > 2 / hz


def is_ws2812(edges: list) -> bool:
    """A WS2812 data stream: every high pulse is shorter than 2 us (bits are 0.3 to 0.9 us high)."""
    highs = [b[1] - a[1] for a, b in zip(edges, edges[1:]) if a[0] == 1 and b[0] == 0]
    return len(highs) >= 8 and max(highs) < 2e-6


def ws2812_frame(edges: list):
    """The last complete WS2812 frame in one slice's (level, at_s) edges: bytes as sent (GRB), or None. As
    Run._ws2812, but a slice's stream counts as ended when its last edge falls: QEMU's edge times can run a
    little past the slice end, so the "line low for 50 us" test against virtual time would drop it."""
    frames, bits, rise, last = [], [], None, None
    for lv, at in edges:
        if lv == 1:
            if last is not None and at - last >= 50e-6 and bits:
                frames.append(bits)
                bits = []
            rise = at
        elif rise is not None:
            bits.append(1 if at - rise > 0.55e-6 else 0)
            last, rise = at, None
    if bits and rise is None:
        frames.append(bits)
    for f in reversed(frames):
        if len(f) % 8 == 0:
            return bytes(int("".join(map(str, f[i:i + 8])), 2) for i in range(0, len(f), 8))
    return None


def pack_rows(rows: list) -> str:
    """Rows of 0/1 pixels packed MSB first per row (each row padded to whole bytes), base64."""
    out = bytearray()
    for row in rows:
        for i in range(0, len(row), 8):
            b = 0
            for j, v in enumerate(row[i:i + 8]):
                b |= (1 if v else 0) << (7 - j)
            out.append(b)
    return base64.b64encode(bytes(out)).decode()


def unpack_rows(data: str, width: int, height: int) -> list:
    raw, stride = base64.b64decode(data), (width + 7) // 8
    return [[raw[y * stride + x // 8] >> (7 - x % 8) & 1 for x in range(width)] for y in range(height)]


CAPTURE_MIN_S, CAPTURE_MAX_S = 0.001, 2.0   # a capture window (virtual seconds)


MAX_PROBES = 4   # voltmeter probes at once (S3-09a)


CAPTURE_MAX_EDGES = 50000                  # per pin: a 25 kHz signal for a whole 2 s window


BOUNCE = (0.0, 0.08, 0.2, 0.35, 0.55, 0.78, 1.0)   # fractions of the bounce time at which the contact flips


def bounce_steps(level: int, seconds: float) -> list:
    """A switch's contact bounce: the new level, then back and forth, settling on it after `seconds`. Contact
    bounce depends on the switch (no datasheet figure here): the caller picks the time, the pattern is fixed."""
    return [(f * seconds, level if k % 2 == 0 else 1 - level) for k, f in enumerate(BOUNCE)]
