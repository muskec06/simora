# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Which source line begins at which address: the ELF file's .debug_line section (DWARF 2 to 5, 32-bit), without a toolchain. Builds with -g have it."""
import posixpath
import struct
from pathlib import Path


class _In:
    def __init__(self, data: bytes, at: int = 0):
        self.data, self.at = data, at

    def u(self, n: int) -> int:
        self.at += n
        return int.from_bytes(self.data[self.at - n:self.at], "little")

    def leb(self, signed: bool = False) -> int:
        value = shift = 0
        while True:
            b = self.u(1)
            value |= (b & 0x7F) << shift
            shift += 7
            if b < 0x80:
                return value - (1 << shift) if signed and b & 0x40 else value

    def text(self) -> str:
        end = self.data.index(b"\0", self.at)
        out, self.at = self.data[self.at:end].decode(errors="replace"), end + 1
        return out


def _sections(data: bytes) -> dict:
    at, = struct.unpack_from("<I", data, 0x20)
    size, count, names = struct.unpack_from("<HHH", data, 0x2E)
    heads = [struct.unpack_from("<10I", data, at + i * size) for i in range(count)]
    at = heads[names][4]
    return {data[at + h[0]:data.index(b"\0", at + h[0])].decode(): data[h[4]:h[4] + h[5]] for h in heads if h[1] != 8}   # SHT_NOBITS


def _entries(r: _In, strings: dict) -> list:
    """A directory or file table of DWARF 5: [{content type: value}]."""
    form = [(r.leb(), r.leb()) for _ in range(r.u(1))]
    out = []
    for _ in range(r.leb()):
        e = {}
        for kind, f in form:
            if f == 0x08:
                e[kind] = r.text()
            elif f in (0x0E, 0x1F):   # strp, line_strp
                e[kind] = _In(strings[f], r.u(4)).text()
            elif f in (0x0B, 0x05, 0x06, 0x07):
                e[kind] = r.u({0x0B: 1, 0x05: 2, 0x06: 4, 0x07: 8}[f])
            elif f == 0x0F:
                e[kind] = r.leb()
            elif f == 0x1E:
                e[kind] = r.u(16)
            else:
                raise ValueError(f"debug_line: a form {f:#x} that this reader does not know")
        out.append(e)
    return out


def _unoptimised(sec: dict) -> set:
    """Offsets in .debug_line of the files that GCC compiled without its optimiser: DW_AT_producer has the options."""
    info, out = _In(sec.get(".debug_info", b"")), set()
    while info.at + 11 < len(info.data):
        length = info.u(4)
        end = info.at + length
        version = info.u(2)
        if version == 5:
            kind = info.u(1)
            wide, abbrev = info.u(1), info.u(4)
            info.u({4: 8, 5: 8, 2: 12, 6: 12}.get(kind, 0))   # skeleton and type units
        else:
            abbrev, wide = info.u(4), info.u(1)
        a, code, producer, table = _In(sec.get(".debug_abbrev", b""), abbrev), info.leb(), "", None
        while (n := a.leb()) and n != code:   # to the first entry's description
            a.leb(), a.u(1)
            while True:
                at, form = a.leb(), a.leb()
                if form == 0x21:
                    a.leb(signed=True)
                if not at and not form:
                    break
        a.leb(), a.u(1)
        while True:
            at, form = a.leb(), a.leb()
            if not at and not form:
                break
            if form in (0x0E, 0x1F):
                text = _In(sec.get(".debug_str" if form == 0x0E else ".debug_line_str", b""), info.u(4)).text()
                producer = text if at == 0x25 else producer   # DW_AT_producer
            elif form == 0x08:
                text = info.text()
                producer = text if at == 0x25 else producer
            elif form in (0x17, 0x06, 0x01, 0x0B, 0x05, 0x07):
                value = info.u({0x17: 4, 0x06: 4, 0x01: wide, 0x0B: 1, 0x05: 2, 0x07: 8}[form])
                table = value if at == 0x10 else table        # DW_AT_stmt_list
            elif form in (0x0F, 0x0D):
                info.leb()
            elif form == 0x21:
                a.leb(signed=True)
            elif form != 0x19:
                break   # a form that no compiler puts there: taken as optimised
        level = [w for w in producer.split() if w.startswith("-O")]
        if table is not None and producer.startswith("GNU C") and (not level or level[-1] == "-O0"):
            out.add(table)
        info.at = end
    return out


def rows(path: Path) -> list:
    """[(address, file, line, begins a statement, the file went through the optimiser)] in the order of the code; a line of 0 ends what comes before. A relative file is relative to the compiler's directory."""
    data = Path(path).read_bytes()
    if data[:6] != b"\x7fELF\x01\x01":
        raise ValueError(f"{path}: not a 32-bit little-endian ELF file")
    sec = _sections(data)
    if ".debug_line" not in sec:
        return []
    strings, r, out = {0x0E: sec.get(".debug_str", b""), 0x1F: sec.get(".debug_line_str", b"")}, _In(sec[".debug_line"]), []
    plain = _unoptimised(sec)
    while r.at + 4 < len(r.data):
        optimised = r.at not in plain
        length = r.u(4)
        end = r.at + length
        if length == 0xFFFFFFFF:
            raise ValueError(f"{path}: 64-bit debug_line")
        version = r.u(2)
        if not 2 <= version <= 5:
            r.at = end
            continue
        if version == 5:
            r.u(2)   # address and segment size
        code = r.u(4) + r.at
        step = r.u(1)
        if version >= 4:
            r.u(1)
        default, base, span, first = r.u(1), int.from_bytes(bytes([r.u(1)]), "little", signed=True), r.u(1), r.u(1)
        args = [r.u(1) for _ in range(first - 1)]
        if version == 5:
            dirs = [d.get(1, "") for d in _entries(r, strings)]
            files = [(e.get(1, ""), e.get(2, 0)) for e in _entries(r, strings)]
        else:
            dirs, files = [""], [("", 0)]
            while d := r.text():
                dirs.append(d)
            while f := r.text():
                files.append((f, r.leb()))
                r.leb(), r.leb()
        names = [posixpath.normpath(posixpath.join(dirs[0], dirs[d] if d < len(dirs) else "", f)) for f, d in files]
        r.at = code
        at, file, line, stmt = 0, 1, 1, bool(default)
        while r.at < end:
            op = r.u(1)
            if op >= first:
                at += (op - first) // span * step
                line += base + (op - first) % span
                out.append((at, names[file] if file < len(names) else "", line, stmt, optimised))
            elif op == 0:
                n = r.leb()
                after, sub = r.at + n, r.u(1)
                if sub == 1:
                    out.append((at, "", 0, True, optimised))
                    at, file, line, stmt = 0, 1, 1, bool(default)
                elif sub == 2:
                    at = r.u(n - 1)
                r.at = after
            elif op == 1:
                out.append((at, names[file] if file < len(names) else "", line, stmt, optimised))
            elif op == 2:
                at += r.leb() * step
            elif op == 3:
                line += r.leb(signed=True)
            elif op == 4:
                file = r.leb()
            elif op == 6:
                stmt = not stmt
            elif op == 8:
                at += (255 - first) // span * step
            elif op == 9:
                at += r.u(2)
            else:
                for _ in range(args[op - 1]):   # column, prologue end, ISA and what later versions add
                    r.leb()
        r.at = end
    return out
