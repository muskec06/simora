# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Which functions of the unchanged firmware a run never reached (phase 30/01), seen from outside: the engine tells when a function's first instruction runs.

Whose functions: those of the object files that PlatformIO leaves beside the ELF file, in build/<env>/src for the app (key `of` names others, such as `verino`).
A function that the compiler put into its caller has no address of its own and is not in the list; one that nothing calls is thrown out by the linker (`not_linked`).

    simora run --coverage <scenario.yaml>      the report's `coverage`, without a scenario key
    simora coverage <report.json> ...          several runs of one firmware together
"""
import json
import re
from pathlib import Path

from .elfsym import functions

OTHERS = ("verino::", "vr::", "std::", "__gnu_cxx::")   # templates and inline functions of libraries, compiled into the app's own objects
MADE = re.compile(r"_GLOBAL__|_Z\d+__static_init|__tcf_|_ZT[hv]|.*D0Ev$")   # by the compiler, not in the source
TYPES = dict(v="void", b="bool", c="char", a="int8_t", h="uint8_t", s="int16_t", t="uint16_t", i="int", j="unsigned", l="long", m="unsigned long", x="int64_t",
             y="uint64_t", f="float", d="double")
CLONE = re.compile(r"\.(isra|part|constprop|lto_priv|cold)\b.*")


def plain(symbol: str) -> str:
    """A C++ symbol as the source has it, without parameters and unnamed namespaces: _ZN12_GLOBAL__N_13digEi -> dig. What it cannot read stays as it is."""
    s = symbol.split(".")[0]
    if not s.startswith("_Z"):
        return s
    lambda_ = re.search(r"(?<=[NMKE])Ul.*?E(\d*)_", s)   # also as a plain function (_FUN)
    outer, _ = _names(s[3:] if s.startswith("_ZZ") else s[2:lambda_.start()] if lambda_ else s[2:])
    if lambda_:
        return " ".join(x for x in (outer, "lambda", str(int(lambda_[1]) + 2 if lambda_[1] else 1)) if x)
    return outer or symbol


def overload(symbol: str) -> str:
    """The parameters of one of several functions of a name: _Z5scalei -> (int); the symbol where they are more than plain numbers and pointers to them."""
    out, more = [], ""
    for c in _names(CLONE.sub("", symbol)[2:])[1]:
        if c in "PRK":
            more = {"P": "*", "R": "&", "K": " const"}[c] + more
        elif c in TYPES:
            out, more = [*out, TYPES[c] + more], ""
        else:
            return f" ({symbol})"
    return f"({', '.join(t for t in out if t != 'void')})" if out and not more else f" ({symbol})"


def _names(s: str) -> tuple:
    """(the qualified name, what follows it: the parameters)."""
    i, parts, nested = 0, [], False
    if s[i:i + 1] == "N":
        i, nested = i + 1, True
        while s[i:i + 1] in ("K", "V", "r", "R", "O"):
            i += 1
    while i < len(s):
        if s.startswith("St", i):
            parts, i = [*parts, "std"], i + 2
        elif s[i] == "L" and s[i + 1:i + 2].isdigit():
            i += 1
        elif s[i].isdigit():
            m = re.match(r"\d+", s[i:])
            i += len(m[0])
            parts, i = [*parts, s[i:i + int(m[0])]], i + int(m[0])
        elif s[i] == "I":   # template arguments
            depth, i = 1, i + 1
            while depth and i < len(s):
                if m := re.match(r"L[a-z]n?\d*E", s[i:]):
                    i += len(m[0])
                elif m := re.match(r"\d+", s[i:]):
                    i += len(m[0]) + int(m[0])
                else:
                    depth += (s[i] in "INXJF") - (s[i] == "E")
                    i += 1
        elif re.match(r"[CD]\d", s[i:]) and parts:
            parts, i = [*parts, ("~" if s[i] == "D" else "") + parts[-1]], i + 2
        elif nested and s[i] != "E" and (m := re.match(r"[a-z][a-zA-Z]", s[i:])):
            parts, i = [*parts, "operator " + m[0]], i + 2
        else:
            break
        if not nested and parts and parts != ["std"]:
            break
    return "::".join(p for p in parts if not p.startswith("_GLOBAL__N")), s[i + nested:]


class Coverage:
    def __init__(self, firmware: Path, want: dict | None = None):
        self.want, build = want or {}, Path(firmware).resolve().parent
        elf = Path(firmware).with_suffix(".elf")
        if not elf.is_file():
            raise ValueError(f"coverage: no ELF file beside {firmware}")
        self.at, self.not_linked, self.hit = {}, [], set()   # address -> names
        linked = {}
        for f in functions(elf):
            linked.setdefault((f["name"], f["file"] if f["local"] else None), f["at"])
        names, gone = {}, set()
        for folder in self.want.get("of", ["src"]):
            objects = sorted((build / folder).rglob("*.o"))
            if not objects:
                raise ValueError(f"coverage: no object files in {build / folder}: whose functions to look at is read from there, so the build directory is needed")
            for o in objects:
                for f in functions(o):
                    sym = f["name"]
                    short = plain(CLONE.sub("", sym))
                    if MADE.match(sym) or ".cold" in sym or (folder == "src" and short.startswith(OTHERS)):
                        continue
                    name = f"{(Path(folder) / o.relative_to(build / folder)).parent / Path(f['file'] or o.stem).name}: {short}"
                    at = linked.get((sym, f["file"] if f["local"] else None))
                    if at is None:
                        gone.add(name)
                    else:
                        names.setdefault(name, {}).setdefault(CLONE.sub("", sym), set()).add(at)
        for name, syms in names.items():
            twice = len(syms) > 1 and len({a for s in syms.values() for a in s}) > 1   # overloads: each with its symbol
            for sym, ats in syms.items():
                for at in ats:
                    self.at.setdefault(at, set()).add(name + overload(sym) if twice else name)
        self.not_linked = sorted(gone - set(names))
        if not self.at:
            raise ValueError(f"coverage: the firmware has no functions of {', '.join(self.want.get('of', ['src']))} with a name (a stripped file, or link-time optimisation)")

    def engine_ends(self, engine):
        """Before an engine is closed: what it saw stays."""
        self.hit |= engine.functions_run() & set(self.at)

    def report(self, engine) -> dict:
        self.engine_ends(engine)
        ran = {n for at in self.hit for n in self.at[at]}
        return share(ran, {n for names in self.at.values() for n in names} - ran, self.not_linked)


def share(ran: set, never: set, not_linked) -> dict:
    return {"functions": len(ran) + len(never), "percent": round(100 * len(ran) / (len(ran) + len(never)), 1), "ran": sorted(ran), "never": sorted(never),
            "not_linked": sorted(not_linked)}


def judge(want: dict, c: dict) -> str:
    """The scenario's `coverage` against the report's: "" or what is wrong."""
    wrong = []
    for name in want.get("ran", ()):
        fits = [n for n in c["ran"] + c["never"] + c["not_linked"] if name in (n, n.split(": ")[1])]
        if not fits:
            wrong.append(f"the firmware has no function {name} (the compiler may have put it into its caller)")
        elif not set(fits) & set(c["ran"]):
            wrong.append(f"{name} never ran" + (": nothing calls it, the linker left it out" if fits[0] in c["not_linked"] else ""))
    if c["percent"] < want.get("min_percent", 0):
        wrong.append(f"{len(c['ran'])} of {c['functions']} functions ran, {c['percent']} %, asked for {want['min_percent']}; never: " + ", ".join(c["never"]))
    return "; ".join(wrong)


def together(reports: list) -> dict:
    """The `coverage` of several runs of one firmware, added up."""
    seen = [r["coverage"] for r in reports]
    names = {frozenset(c["ran"] + c["never"]) for c in seen}
    if len(names) > 1:
        raise ValueError("these runs are not of one firmware: their lists of functions differ")
    ran = {n for c in seen for n in c["ran"]}
    return share(ran, set(next(iter(names))) - ran, seen[0]["not_linked"])


def text(c: dict) -> str:
    out = [f"coverage: {len(c['ran'])} of {c['functions']} functions ran ({c['percent']} %)"]
    out += [f"  never ran: {n}" for n in c["never"]] + [f"  not in the firmware, nothing calls it: {n}" for n in c["not_linked"]]
    return "\n".join(out)


def main(paths: list, min_percent: float, as_json: bool) -> int:
    reports = [json.loads(Path(p).read_text()) for p in paths]
    if bad := [str(p) for p, r in zip(paths, reports) if "coverage" not in r]:
        print(f"error: no coverage in {', '.join(bad)}: run with --coverage or the scenario key")
        return 2
    try:
        c = together(reports)
    except ValueError as ex:
        print(f"error: {ex}")
        return 2
    print(json.dumps(c, indent=1) if as_json else text(c))
    return 1 if c["percent"] < min_percent else 0
