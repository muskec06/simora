# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""JUnit XML (simora/junit.py) from a run report, eval results and a selftest."""
from xml.etree import ElementTree as ET

from simora.junit import from_eval, from_report, from_selftest


def test_a_report_becomes_a_suite_with_a_case_per_step(tmp_path):
    rep = {"scenario": "x/scenario-esp32.yaml", "result": "fail", "time_wall_s": 3.2,
           "steps": [{"n": 1, "step": "expect uart 'ready'", "result": "pass"},
                     {"n": 2, "step": "expect uart 'T='", "result": "fail", "hint": "never printed"},
                     {"n": 3, "step": "set", "result": "skipped"}],
           "proof": {"proven": False, "lenient": ["env"]}}
    from_report(rep, tmp_path / "j.xml")
    s = ET.parse(tmp_path / "j.xml").getroot().find("testsuite")
    assert (s.get("name"), s.get("tests"), s.get("failures"), s.get("skipped")) == ("scenario-esp32", "3", "1", "1")
    failed = s.findall("testcase")[1]
    assert failed.get("name") == "02 expect uart 'T='" and failed.find("failure").get("message") == "never printed"
    assert "lenient" in s.find("system-out").text


def test_an_engine_error_is_an_errored_case(tmp_path):
    from_report({"scenario": "s.yaml", "result": "error", "error": "QEMU did not stop"}, tmp_path / "j.xml")
    s = ET.parse(tmp_path / "j.xml").getroot().find("testsuite")
    assert s.get("errors") == "1" and s.find("testcase/error").text == "QEMU did not stop"


def test_eval_results_give_a_suite_per_model(tmp_path):
    res = [{"task": "a", "model": "m1", "pass": True, "built": True, "seconds": 5, "checks": []},
           {"task": "a", "model": "m1", "pass": False, "built": True, "seconds": 4,
            "checks": [{"ok": False, "detail": "LED should be on"}]},
           {"task": "b", "model": "m2", "pass": False, "built": False, "seconds": 1, "checks": []}]
    from_eval(res, tmp_path / "e.xml")
    suites = {s.get("name"): s for s in ET.parse(tmp_path / "e.xml").getroot()}
    assert [c.get("name") for c in suites["m1"]] == ["a #1", "a #2"] and suites["m1"].get("failures") == "1"
    assert suites["m2"].find("testcase/failure").text == "not built"
    from_selftest([("a", "reference", True, ""), ("a", "broken", False, "passed: all checks ok")], tmp_path / "s.xml")
    assert ET.parse(tmp_path / "s.xml").getroot().find("testsuite").get("failures") == "1"
