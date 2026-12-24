# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench's LTE modem (S3-11d): found from the app's source like the Modbus meter."""
import pytest

from simora import app

SRC = ('#include <quectel.h>\n#include "pins.h"\nvr::Uart uart{pins::UART_MODEM, 115200};\nQuectel modem{uart};\n'
       'VR_APP() {}\n')


@pytest.mark.verino
def test_modem_pins_come_from_the_buses_example_uart():
    lines = app.bus_pins("blackpill", {"src/app.cpp": SRC}, {})
    assert len(lines) == 1 and lines[0].startswith("constexpr vr::UartBus UART_MODEM{2, 0 * 16 + 2, 0 * 16 + 3}")
    assert "(UART_GPS)" in lines[0]
    taken = {2: "lamp"}   # a part already on PA2: the solver finds another UART
    line = app.bus_pins("blackpill", {"src/app.cpp": SRC}, taken)[0]
    assert "UART_MODEM{" in line and "{2, " not in line and "pin solver" in line and taken.pop(2) == "lamp" and len(taken) == 2


def test_a_quectel_object_puts_the_modem_on_its_uart():
    files = {"src/app.cpp": SRC, "include/pins.h": "constexpr vr::UartBus UART_MODEM{2, 2, 3};"}
    assert app.wants_buses("blackpill", files)["modem"] == dict(app.WORKBENCH_MODEM, uart=2)
    own = {"src/app.cpp": SRC.replace("pins::UART_MODEM", "vr::UartBus{6, 11, 12}")}
    assert app.wants_buses("blackpill", own)["modem"]["uart"] == 6
    assert "modem" not in app.wants_buses("blackpill", {"src/app.cpp": "VR_APP() {}"})
    with pytest.raises(ValueError):
        app.wants_buses("blackpill", {"src/app.cpp": "Quectel modem{uart};"})


def test_the_session_gets_the_broker_and_http_with_the_modem(tmp_path):
    import yaml
    p = app.session_file("blackpill", [], tmp_path / "fw.elf", tmp_path, buses={"modem": dict(app.WORKBENCH_MODEM, uart=2)})
    spec = yaml.safe_load(p.read_text())
    assert set(spec["services"]) == {"mqtt", "http", "modem"}
