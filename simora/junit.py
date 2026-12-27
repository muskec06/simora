# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""JUnit XML for CI (plan S3-08d): `simora run --junit FILE` and `simora eval --junit FILE`.

A scenario is a test suite and each step a test case (a failed step carries its hint, an engine error is one
errored case); an eval is a suite per model with a case per task (failed checks in the message; a selftest:
the reference must pass and the broken app fail). Plain XML from the standard library, the shape most CI
readers take (testsuites > testsuite > testcase > failure | error | skipped).
"""
from pathlib import Path
from xml.etree import ElementTree as ET


def _suite(root, name: str, cases: list, seconds: float = 0.0):
    s = ET.SubElement(root, "testsuite", name=name, tests=str(len(cases)), time=f"{seconds:.3f}",
                      failures=str(sum(c[2] == "failure" for c in cases)), errors=str(sum(c[2] == "error" for c in cases)),
                      skipped=str(sum(c[2] == "skipped" for c in cases)))
    for case_name, classname, kind, message, t in cases:
        c = ET.SubElement(s, "testcase", name=case_name, classname=classname, time=f"{t:.3f}")
        if kind in ("failure", "error"):
            ET.SubElement(c, kind, message=message[:500]).text = message
        elif kind == "skipped":
            ET.SubElement(c, "skipped")
    return s


def _write(root, path: Path):
    ET.indent(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def from_report(report: dict, path: Path):
    """One scenario's report.json -> a suite with a case per step."""
    name = Path(report.get("scenario", "scenario")).stem
    cases = []
    for s in report.get("steps", []):
        kind = {"fail": "failure", "skipped": "skipped"}.get(s["result"], "pass")
        cases.append((f"{s['n']:02d} {s['step']}", name, kind, s.get("hint", ""), 0.0))
    if life := report.get("flash_life"):
        cases.append(("flash_years", name, "failure" if report.get("result") == "fail" and "asks for" in life else "pass", life, 0.0))
    if why := report.get("power_wrong"):
        cases.append(("power_time", name, "failure", why, 0.0))
    if why := report.get("stack_wrong"):
        cases.append(("stacks", name, "failure", why, 0.0))
    if why := report.get("coverage_wrong"):
        cases.append(("coverage", name, "failure", why, 0.0))
    if why := report.get("heap_wrong"):
        cases.append(("heap", name, "failure", why, 0.0))
    if why := report.get("battery_wrong"):
        cases.append(("battery", name, "failure", why, 0.0))
    if report.get("result") == "error":
        cases.append(("run", name, "error", report.get("error") or "; ".join(report.get("problems") or []), 0.0))
    pf = report.get("proof") or {}
    if pf and not pf.get("proven"):   # a pass that cannot vouch for everything is said in the output, not failed
        props = ET.Element("system-out")
        props.text = f"not proven: {pf}"
    root = ET.Element("testsuites", name="simora")
    s = _suite(root, name, cases, float(report.get("time_wall_s") or 0))
    if pf and not pf.get("proven"):
        s.append(props)
    _write(root, path)


def from_eval(results: list, path: Path):
    """results.json's results -> a suite per model, a case per task run."""
    root = ET.Element("testsuites", name="simora eval")
    by_model: dict = {}
    for r in results:
        by_model.setdefault(r["model"], []).append(r)
    for model, rs in by_model.items():
        cases = []
        for i, r in enumerate(rs):
            failed = [c["detail"] for c in r.get("checks", []) if not c["ok"]]
            msg = "not built" if not r.get("built") else "; ".join(failed)
            name = r["task"] + (f" #{i + 1}" if sum(x["task"] == r["task"] for x in rs) > 1 else "")
            cases.append((name, model, "pass" if r["pass"] else "failure", msg, float(r.get("seconds") or 0)))
        _suite(root, model, cases, sum(c[4] for c in cases))
    _write(root, path)


def from_selftest(rows: list, path: Path):
    """rows: (task, which, ok, detail) -> one suite; ok means the app did what it should (pass or fail)."""
    root = ET.Element("testsuites", name="simora eval selftest")
    _suite(root, "selftest", [(f"{t} {w}", "selftest", "pass" if ok else "failure", d, 0.0) for t, w, ok, d in rows])
    _write(root, path)
