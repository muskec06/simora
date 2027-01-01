# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
import json

from simora.margins import last_run, narrow
from simora.runtext import _describe

WAIT = {"expect": {"uart": "TICK 1", "within": "500ms"}}
GONE = {"expect": {"uart": "TICK 2", "absent": True, "within": "350ms"}}


def met(took):
    return {"result": "pass", "window_s": 0.5, "took_s": took}


def test_a_wait_met_in_the_last_fifth_of_its_window_is_narrow():
    assert [x["n"] for x in narrow([WAIT, WAIT], [met(0.4), met(0.41)])] == [2]
    assert narrow([{"set": {}}], [{"result": "done"}]) == []


def test_a_wait_behind_an_absent_step_measures_a_time_on_purpose():
    assert narrow([GONE, WAIT], [{"result": "pass"}, met(0.49)]) == []
    assert len(narrow([WAIT, WAIT], [met(0.1), met(0.49)])) == 1


def test_the_last_run_speaks_only_for_the_scenario_that_it_ran(tmp_path):
    scenario = tmp_path / "scenario-x.yaml"
    scenario.write_text(json.dumps({"steps": [WAIT]}))
    assert last_run(scenario) == []
    report = tmp_path / ".simora" / "scenario-x" / "report.json"
    report.parent.mkdir(parents=True)
    report.write_text(json.dumps({"result": "pass", "steps": [{"step": _describe(WAIT), **met(0.45)}]}))
    assert len(last_run(scenario)) == 1 and "450 of 500 ms" in last_run(scenario)[0]
    scenario.write_text(json.dumps({"steps": [{"expect": {"uart": "TICK 1", "within": "2s"}}]}))   # widened since
    assert last_run(scenario) == []
