# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Flash wear (simora/flashwear.py): erases from the engines' logs, life of the most used sector = endurance x interval."""
import pytest

from simora.flashwear import YEAR_S, FlashWear, life_text

STM32 = {"engine": "renode", "platform": "stm32:STM32G071RB"}


def worn(board, times, address=0x0801C000):
    w = FlashWear(board)
    for t in times:
        w.erased(address, t)
    return w


@pytest.mark.parametrize("board, cycles", [(STM32, 10_000), ({"engine": "renode", "platform": "platforms/boards/mimxrt1064_evk.repl"}, 100_000),
                                           ({"engine": "qemu", "machine": "esp32"}, 100_000)])
def test_life_is_cycles_times_interval(board, cycles):
    every = 600.0
    got = worn(board, [5 + every * k for k in range(4)]).summary(5 + every * 3)
    assert got["worst"]["life_years"] == pytest.approx(cycles * every / YEAR_S, rel=0.01) and got["erases"] == 4


def test_two_erases_are_no_pace():
    w = worn(STM32, [0, 1])
    assert "life_years" not in w.summary(2)["worst"] and w.note(2) == ""


def test_a_burst_and_then_quiet_is_not_the_pace():
    w = worn(STM32, range(6))
    assert w.note(5) and w.summary(4000)["worst"]["life_years"] == pytest.approx(10_000 * 3995 / YEAR_S, rel=0.01) and not w.note(4000)


def test_the_note_only_below_the_limit():
    w = worn(STM32, range(0, 60, 10))   # 10,000 x 10 s = 27.8 hours
    assert "27.8 hours" in w.note(50) and "0x0801c000" in w.note(50)
    assert not w.note(50, years=0.001)


def test_unasked_it_waits_for_six_erases():   # an update erases its state sector three times and is done
    w = worn(STM32, [0, 1, 2])
    assert not w.note(2) and w.note(2, years=1)


def test_reads_the_logs_of_both_engines(tmp_path):
    for board, line in ((STM32, "[11:13:23.0915]  [INFO] flash_controller: flash erase 0x0801C000 0x800\n"),
                        ({"engine": "qemu"}, "m25p80_flash_erase [0x55d0] offset = 0xa000, len = 4096\n")):
        log = tmp_path / "engine.log"
        log.write_text("noise\n" + line)
        w = FlashWear(board)
        w.poll(str(log), 1.0)
        with open(log, "a") as f:
            f.write(line + line[:20])   # a line that is not finished waits
        w.poll(str(log), 2.0)
        log.write_text(line)            # a new engine after a power cut: its log starts again
        w.poll(str(log), 3.0)
        (sector,) = w.sectors.values()
        assert sector == [3, 1.0, 3.0]


def test_words():
    assert [life_text(y) for y in (2, 0.1, 0.001)] == ["2.0 years", "37 days", "8.8 hours"]


def test_junit_has_a_case_for_the_flash(tmp_path):
    from simora.junit import from_report
    for result, life, failures in (("fail", "worn out after 2 days; the scenario asks for 1.0 years", "1"), ("pass", "not known: no sector", "0")):
        from_report({"scenario": "x.yaml", "result": result, "steps": [], "flash_life": life}, tmp_path / "j.xml")
        assert f'failures="{failures}"' in (tmp_path / "j.xml").read_text()


def test_flash_years_on_esp_emulator_only_without_a_power_cut(tmp_path):
    from simora.check import check as load
    text = "board: {name: x, engine: esp-emu, machine: esp32c6}\nfirmware: x.elf\nflash_years: 5\nsteps: [{expect: {uart: x}}, {power: cycle}]\n"
    (tmp_path / "s.yaml").write_text(text)
    assert any("flash_years" in p for p in load(tmp_path / "s.yaml")[2])
    (tmp_path / "s.yaml").write_text(text.replace("esp-emu", "qemu").replace("esp32c6", "esp32"))
    assert not any("flash_years" in p for p in load(tmp_path / "s.yaml")[2])
    (tmp_path / "s.yaml").write_text(text.replace(", {power: cycle}", ""))
    assert not any("flash_years" in p for p in load(tmp_path / "s.yaml")[2])
