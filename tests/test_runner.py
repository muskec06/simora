"""Runner logic without an engine: durations, step names, expectations and hints."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import runner  # noqa: E402
from simora.engines.renode import ANSI, PROMPT  # noqa: E402


def test_seconds():
    assert runner.seconds("2s") == 2.0 and runner.seconds("500ms") == 0.5 and runner.seconds(3) == 3.0
    with pytest.raises(ValueError):
        runner.seconds("two seconds")


def test_describe():
    assert runner._describe({"expect": {"uart": "T=1", "within": "1s"}}) == "uart /T=1/ within 1s"
    assert runner._describe({"expect": {"uart": "boot", "absent": True, "within": "3s"}}) == "no uart /boot/ for 3s"
    assert runner._describe({"expect": {"i2c": {"device": "bme280", "write": [0xF4, 0x27]}}}) == "i2c bme280 write F4 27"
    assert runner._describe({"set": {"bme280": {"temperature_c": 30}}}) == "set bme280.temperature_c=30"


class FakeServer:
    address = 0x76
    trace = [(0.6, "W 76 F2 01"), (0.6, "W 76 F4 27"), (1.0, "R 76 F7 > 65")]


def fake_run(uart):
    r = runner.Run.__new__(runner.Run)
    r.uart, r.parts, r.board = uart, {"bme280": FakeServer()}, {"uart": "usart1"}
    return r


def test_uart_expectation_only_looks_after_the_mark():
    r = fake_run([(0.5, "T=25.08"), (1.0, "T=31.50")])
    assert r._expect({"uart": r"T=25\.08"}, 0, 0) == (True, {"at_s": 0.5, "line": "T=25.08"})
    assert r._expect({"uart": r"T=25\.08"}, 1, 0) == (False, None)


def test_i2c_expectation_and_hint():
    r = fake_run([])
    assert r._expect({"i2c": {"device": "bme280", "write": [0xF4, 0x27]}}, 0, 0)[0]
    assert not r._expect({"i2c": {"device": "bme280", "write": [0xF4, 0x25]}}, 0, 0)[0]
    assert r._hint({"i2c": {"device": "bme280", "write": [0xF4, 0x25]}}) == "writes seen: W 76 F2 01; W 76 F4 27"


def test_hints_for_uart():
    assert "no output on usart1" in fake_run([])._hint({"uart": "x"})
    assert "fatal error: [F] BME280 missing" in fake_run([(0.1, "[F] BME280 missing")])._hint({"uart": "x"})
    assert "last line: 'T=1'" in fake_run([(0.1, "T=1")])._hint({"uart": "x"})


def test_monitor_prompt_after_ansi_and_telnet_bytes():
    raw = b"\xff\xfd\x00\x1b[0mRenode, version 1.15.3\n\r\x1b[31;1m(monitor) \x1b[0m"
    text = ANSI.sub(b"", raw).decode().replace("\r", "")
    assert PROMPT.search(text) and text.startswith("Renode")
    assert PROMPT.search("x\n(simora) ")


def test_http_response_ends_at_content_length():
    from simora.runner import _http_complete
    head = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 12\r\n\r\n"
    assert _http_complete(head + b'{"led":true}')            # esp_http_server keeps the socket open: stop here
    assert not _http_complete(head + b'{"led":')             # twin: body not all there yet
    assert not _http_complete(b"HTTP/1.0 200 OK\r\n\r\nno length")   # no Content-Length: read to the close
    assert not _http_complete(b"HTTP/1.1 200 OK\r\nContent-Le")
