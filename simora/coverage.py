# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Which functions and lines of the unchanged firmware a run never reached (phase 30), seen from outside: the engine tells when the first instruction of a function
or of a line runs.

Whose functions: those of the object files that PlatformIO leaves beside the ELF file, in build/<env>/src for the app (key `of` names others, such as `verino`).
A function that the compiler put into its caller has no address of its own and is not in the list; one that nothing calls is thrown out by the linker (`not_linked`).

Lines need debug information (`build_src_flags = -g`; the code stays the same): the first address of each statement, as the compiler tells it. Those of the project's own
files count, headers too. With the app's files compiled with -O0 the lines are exact, equal to gcov's (checks/coverage_lines.py). The optimiser merges lines, moves code ahead of its branch and
turns short branches into instructions that take effect or not: `lines_exact` is false then. What the line table shows of it is `unsure`: a line merged into another that
ran, and a jump or return that did not run, since another path may have its own. What it does not show can be wrong, in both directions.

    simora run --coverage <scenario.yaml>      the report's `coverage`, without a scenario key
    simora coverage <report.json> ...          several runs of one firmware together; --lcov FILE writes what genhtml, Codecov and editors read
"""
import json
import re
from pathlib import Path

from .dwarfline import rows
from .elfsym import conditional, functions, jumps

OTHERS = ("verino::", "vr::", "std::", "__gnu_cxx::")   # templates and inline functions of libraries, compiled into the app's own objects
MADE = re.compile(r"_GLOBAL__|_Z\d+__static_init|__tcf_|_ZT[hv]|.*D0Ev$")   # by the compiler, not in the source
TYPES = dict(v="void", b="bool", c="char", a="int8_t", h="uint8_t", s="int16_t", t="uint16_t", i="int", j="unsigned", l="long", m="unsigned long", x="int64_t",
             y="uint64_t", f="float", d="double")
NEVER, UNSURE, RAN = 0, 1, 2
STATES = {RAN: "ran", NEVER: "never", UNSURE: "unsure"}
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
    def __init__(self, firmware: Path, want: dict | None = None, root: Path | None = None):
        """root: the project's folder when the firmware was copied out of its build directory (simora/build.py)."""
        self.want, build = want or {}, Path(firmware).resolve().parent
        elf = Path(firmware).with_suffix(".elf")
        if not elf.is_file():
            raise ValueError(f"coverage: no ELF file beside {firmware}")
        self.at, self.not_linked, self.hit = {}, [], set()   # address -> names
        self.build, linked, size = build, {}, {}
        self.root = Path(root) if root else build.parents[2] if build.parent.parent.name == ".pio" else None
        for f in functions(elf):
            linked.setdefault((f["name"], f["file"] if f["local"] else None), f["at"])
            size[f["at"]] = max(f["size"], size.get(f["at"], 0))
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

        self.spans = []   # the functions' code, for an engine that watches ranges
        for lo in sorted(self.at):
            hi = lo + size[lo]
            if self.spans and lo <= self.spans[-1][1]:
                self.spans[-1][1] = max(hi, self.spans[-1][1])
            else:
                self.spans.append([lo, hi])
        self.plain, self.exact = set(), True   # addresses in files compiled with -O0, and whether all are
        self.lines, self.shared = {}, []   # address -> the lines whose code begins there; (address, line) where a line has no code of its own
        self._lines(rows(elf), conditional(elf, self.spans))
        self.glue = jumps(elf, [at for at in self.lines if at not in self.plain])
        self.addresses = set(self.at) | set(self.lines) | {at for at, _ in self.shared}

    def _lines(self, table: list, maybe: set):
        """Where the lines of the project's own files have code. Of several at one address the last has it; the others were merged into it. Code of a line that
        does not begin its statement may have been moved there to run earlier than the statement."""
        root = self.root.as_posix() + "/" if self.root else None
        spans, here = iter(self.spans), {}
        span = next(spans)
        for at, file, line, statement, optimised in sorted((r for r in table if r[2]), key=lambda r: r[0]):   # stable: the order at one address stays
            while span and at >= span[1]:
                span = next(spans, None)
            if span is None:
                break
            if at >= span[0]:
                if not optimised:
                    self.plain.add(at)
                here.setdefault(at, []).append(((file[len(root):] if root and file.startswith(root) else file, line), statement))
        for at, found in here.items():
            last = found[-1][0]
            sure = {f for f, _ in found} if at in self.plain else {last} if at not in maybe and (last, True) in found else set()
            if at in self.at:   # a function's first line, where its braces open
                sure.add(found[0][0])
            own = [f for f in dict.fromkeys(f for f, _ in found) if not f[0].startswith(("/", "."))]
            self.exact &= at in self.plain or not own
            self.lines[at] = [f for f in own if f in sure]
            self.shared += [(at, f) for f in own if f not in sure]

    def engine_ends(self, engine):
        """Before an engine is closed: what it saw stays."""
        self.hit |= engine.code_run() & self.addresses

    def report(self, engine) -> dict:
        self.engine_ends(engine)
        ran = {n for at in self.hit & set(self.at) for n in self.at[at]}
        lines = {}
        for at, (file, line), state in [*((at, f, RAN) for at, of in self.lines.items() for f in of), *((at, f, UNSURE) for at, f in self.shared)]:
            of = lines.setdefault(file, {})
            of[line] = max(of.get(line, NEVER), state if at in self.hit else UNSURE if at in self.glue else NEVER)
        return share(ran, {n for names in self.at.values() for n in names} - ran, self.not_linked, lines, self.exact)


def share(ran: set, never: set, not_linked, lines: dict, exact: bool) -> dict:
    """lines: {file: {line: NEVER, UNSURE or RAN}}, {} without debug information."""
    out = {"functions": len(ran) + len(never), "percent": round(100 * len(ran) / (len(ran) + len(never)), 1), "ran": sorted(ran), "never": sorted(never),
           "not_linked": sorted(not_linked)}
    if lines:
        known = [state for of in lines.values() for state in of.values() if state != UNSURE]
        out |= {"lines_exact": exact, "lines_percent": round(100 * known.count(RAN) / max(len(known), 1), 1),
                "lines": {f: {name: sorted(n for n, state in of.items() if state == kind) for kind, name in STATES.items()} for f, of in sorted(lines.items())}}
    return out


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
    if "min_lines_percent" in want:
        if "lines" not in c:
            wrong.append("no line numbers in the firmware: build the app with `build_src_flags = -g` (the code stays the same)")
        elif c["lines_percent"] < want["min_lines_percent"]:
            wrong.append(f"{c['lines_percent']} % of the lines ran, asked for {want['min_lines_percent']}; never: " + ", ".join(spans_of(c, "never")))
    return "; ".join(wrong)


def spans_of(c: dict, state: str) -> list:
    """The lines of a state: ["src/app.cpp:12-14", ...]; neighbours in the list of lines with code stand together."""
    out = []
    for file, of in c.get("lines", {}).items():
        wanted, group = set(of[state]), []
        for n in [*sorted(n for kind in STATES.values() for n in of[kind]), None]:
            if n in wanted:
                group.append(n)
            elif group:
                out.append(f"{file}:{group[0]}" + (f"-{group[-1]}" if len(group) > 1 else ""))
                group = []
    return out


def lcov(c: dict) -> str:
    """The lines as an lcov tracefile. The count is 1 or 0: how often a line ran is not known. Lines that are not known are left out."""
    out = []
    for file, of in c["lines"].items():
        out += ["TN:simora", f"SF:{file}", *(f"DA:{n},{int(n in set(of['ran']))}" for n in sorted(of["ran"] + of["never"])),
                f"LF:{len(of['ran']) + len(of['never'])}", f"LH:{len(of['ran'])}", "end_of_record"]
    return "\n".join(out) + "\n"


def together(reports: list) -> dict:
    """The `coverage` of several runs of one firmware, added up."""
    seen = [r["coverage"] for r in reports]
    names = {frozenset(c["ran"] + c["never"]) for c in seen}
    if len(names) > 1:
        raise ValueError("these runs are not of one firmware: their lists of functions differ")
    ran = {n for c in seen for n in c["ran"]}
    lines = {}
    for c in seen:
        for file, of in c.get("lines", {}).items():
            seen_ = lines.setdefault(file, {})
            for kind, name in STATES.items():
                seen_.update({n: max(seen_.get(n, NEVER), kind) for n in of[name]})
    return share(ran, set(next(iter(names))) - ran, seen[0]["not_linked"], lines, all(c.get("lines_exact") for c in seen))


def text(c: dict) -> str:
    out = [f"coverage: {len(c['ran'])} of {c['functions']} functions ran ({c['percent']} %)"]
    out += [f"  never ran: {n}" for n in c["never"]] + [f"  not in the firmware, nothing calls it: {n}" for n in c["not_linked"]]
    if "lines" in c:
        count = {name: sum(len(of[name]) for of in c["lines"].values()) for name in STATES.values()}
        out += [f"  lines: {count['ran']} ran, {count['never']} never" + (f", {count['unsure']} not known" if count["unsure"] else "") + ("" if c["lines_exact"] else " (about)")]
        out += [f"  never ran: {', '.join(spans_of(c, 'never'))}"] if count["never"] else []
        if not c["lines_exact"]:
            out += ["  about: the optimiser moved and merged code; `build_src_flags = -g -O0` for the app's own files makes the lines exact"]
        if unsure := spans_of(c, "unsure"):
            out += [f"  not known, merged with others by the optimiser: {', '.join(unsure)}"]
    return "\n".join(out)


def write_lcov(c: dict, path: Path) -> str:
    """"" or why there is nothing to write."""
    if "lines" not in c:
        return "lcov: no line numbers in the firmware: build the app with `build_src_flags = -g` (the code stays the same)"
    Path(path).write_text(lcov(c))
    return ""


def main(paths: list, min_percent: float, as_json: bool, lcov_to: Path | None = None) -> int:
    reports = [json.loads(Path(p).read_text()) for p in paths]
    if bad := [str(p) for p, r in zip(paths, reports) if "coverage" not in r]:
        print(f"error: no coverage in {', '.join(bad)}: run with --coverage or the scenario key")
        return 2
    try:
        c = together(reports)
    except ValueError as ex:
        print(f"error: {ex}")
        return 2
    if lcov_to and (why := write_lcov(c, lcov_to)):
        print(f"error: {why}")
        return 2
    print(json.dumps(c, indent=1) if as_json else text(c))
    return 1 if c["percent"] < min_percent else 0
