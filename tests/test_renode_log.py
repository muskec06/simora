# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The Renode log cap: past SIMORA_ENGINE_LOG_MB only errors are logged (a firmware fault loop filled the disk)."""
from simora.engines import renode


def test_log_over_the_cap_switches_renode_to_errors_once(tmp_path, monkeypatch):
    monkeypatch.setattr(renode, "LOG_CAP", 1000)
    e = renode.Renode.__new__(renode.Renode)
    sent = []
    e.cmd = lambda line, timeout=60: sent.append(line) or ""
    e._log_path, e._log_muted = tmp_path / "renode.log", False
    e._log_path.write_text("x" * 999)
    e._cap_log()
    assert sent == []
    e._log_path.write_text("x" * 1001)
    e._cap_log()
    e._cap_log()
    assert sent == ["logLevel 3"] and "only errors" in e._log_path.read_text()


def test_bus_faults_counts_unmapped_accesses_across_calls(tmp_path):
    e = renode.Renode.__new__(renode.Renode)
    e._log_path = tmp_path / "renode.log"
    line = "[07:53:49.5850]  [WARNING] sysbus: [cpu: 0x80073E0] ReadByte from non existing peripheral at 0x2005439{}.\n"
    e._log_path.write_text("[INFO] simora: Machine started.\n")
    assert e.bus_faults() is None
    with open(e._log_path, "a") as f:
        f.write(line.format("E") + line.format("F"))
    first = e.bus_faults()
    with open(e._log_path, "a") as f:
        f.write("[WARNING] sysbus: [cpu: 0x8000100] WriteDoubleWord to non existing peripheral at 0x60000000.\n")
    both = e.bus_faults()
    assert first["count"] == 2 and first["first"] == {"pc": "0x80073E0", "access": "ReadByte", "address": "0x2005439E"}
    assert both["count"] == 3 and both["last"]["access"] == "WriteDoubleWord" and both["first"] == first["first"]


def test_a_pwm_on_an_input_pin_is_a_fault_of_the_chips_setup(tmp_path):
    e = renode.Renode.__new__(renode.Renode)
    e._log_path = tmp_path / "renode.log"
    e._log_path.write_text("[ERROR] pwm0: Simora: PWM on P0.14, which is not an output (DIR)\n")
    assert e.setup_faults() == [("pwm0", "output P0.14")]
    e._log_path.write_text("[INFO] pwm0: nothing\n")
    assert e.setup_faults() == []
