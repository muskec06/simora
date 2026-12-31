# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""esp-emulator adapter: message encoding, claims, time across a chip reset, buses. A small stand-in plays the emulator's side;
the scenarios on the ESP32-C6 (spikes/*/sim/scenario-esp32c6.yaml) run the real one."""
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simora import model  # noqa: E402
from simora.bridge import ModelServer, SpiBusServer  # noqa: E402
from simora.check import _esp_emu, check  # noqa: E402
from simora.engines import espemu  # noqa: E402
from simora.engines.espemu import CanOut, EspEmu, Link, UartOut, can_bytes, can_frame, edge_levels, fields, num, packed, sub, varint  # noqa: E402
from simora.engines.netns import NetNs  # noqa: E402
from simora.engines.renode import EngineError  # noqa: E402

BOARD = {"engine": "esp-emu", "machine": "esp32c6",
         "buses": {"i2c0": {"sda": "GPIO6", "scl": "GPIO7"}, "spi2": {"sck": "GPIO21", "mosi": "GPIO19", "miso": "GPIO20"}},
         "parts": [{"name": "e", "model": "eeprom_24lc256", "bus": "i2c0", "address": 0x50}]}


def test_varints_and_fields():
    # protobuf documentation: 150 is 96 01, and field 1 with 150 is 08 96 01
    assert varint(150) == b"\x96\x01" and num(1, 150) == b"\x08\x96\x01"
    assert sub(2, b"testing") == b"\x12\x07testing"
    assert fields(num(1, 1 << 40) + sub(3, b"ab")) == {1: 1 << 40, 3: b"ab"}
    assert packed(varint(300) + varint(900)) == [300, 900]


def test_edges_toggle_after_each_width():
    assert edge_levels(1, [300, 900], 1000) == [(1, 1000), (0, 1300), (1, 2200)]


def test_claims_name_the_pads():
    got = [fields(c) for c in espemu.claims(BOARD, ["GPIO23"], {})]
    assert fields(got[0][2]) == {1: 0x50, 2: 7, 3: 6}                 # address, SCL, SDA
    pins = fields(next(c[1] for c in got if 1 in c))
    assert pins[1] == (1 << 31) - 1 and pins[4] == 1 << 23
    assert [fields(c[5])[1] for c in got if 5 in c] == list(range(7))  # ADC1: GPIO0..GPIO6
    assert 23 in got[-1]                                               # the clock


def test_board_checks():
    assert _esp_emu(BOARD, {}) == []
    assert "esp32c6 runs on engine esp-emu only" in _esp_emu(dict(BOARD, engine="qemu"), {})[0]
    assert "no pads" in _esp_emu(dict(BOARD, buses={}), {})[0]
    assert "GPIO31" in _esp_emu(dict(BOARD, buses={"i2c0": {"sda": "GPIO31", "scl": "GPIO7"}}), {})[0]
    assert _esp_emu(BOARD, {"espnow": {}}) == ["services.espnow: not on esp-emu boards yet"]
    assert "pads of the CAN controller" in _esp_emu(BOARD, {"can": {}})[0]
    assert "pads of UART1" in _esp_emu(BOARD, {"gps": {"uart": 1}})[0]
    assert "UART1" in _esp_emu(BOARD, {"gps": {"uart": 2}})[0]
    assert _esp_emu({"engine": "qemu", "buses": {}}, {}) == ["board.buses: only for esp-emu boards"]


class Proc:
    def poll(self):
        return None

    def kill(self):
        pass

    def wait(self, timeout):
        pass


@pytest.fixture
def rig(tmp_path):
    """An EspEmu without its process: (engine, the emulator's end of the socket, models)."""
    ours, theirs = socket.socketpair()
    ours.settimeout(5)
    theirs.settimeout(5)
    e = EspEmu.__new__(EspEmu)
    e.uart_path, e._raw_path, e._raw_off = tmp_path / "uart.log", tmp_path / "uart.raw", 0
    e._raw_path.write_bytes(b"")
    e.now, e.max_overshoot_s, e.analog_events = 0.0, 0.0, []
    e._base = e._chip = e._granted = e._n = 0
    e._nobody, e._board = [], {"buses": {"i2c0": {}}}
    e._unowned, e._was, e._falls = {}, {}, {}
    e._by_gpio, e._asked_free, e._taken, e._spi_buses, e.spi = set(), set(), set(), set(), {}
    e._waiting, e._reset_at, e._queue, e._events, e._pwm, e._open_reads, e._level = False, None, [], [], [], {}, {}
    e._cs_fell, e._runs = {}, set()
    e._cs_rose, e._cs_again = {}, {}
    e._cs_stands, e._cs_owned = {}, set()
    e.sock, e.proc = ours, Proc()
    e._sensors, e._uart, e._control, e._uart_in, e._uart_out = {}, None, None, bytearray(), UartOut()
    e._can, e._can_out, e._net, e._paced = None, CanOut(), None, False
    e.log = e._raw = open(tmp_path / "log", "w")
    ee, fl = model.load("eeprom_24lc256"), model.load("w25q32")
    srv, spi = ModelServer(ee, 0x50, lambda: 0.0), SpiBusServer([("f", "GPIO18", fl)], lambda: 0.0)
    e.links, e.spi = {0x50: Link(srv.port)}, {2: (Link(spi.port), [18], [])}
    yield e, theirs, ee
    e.close()
    theirs.close()
    srv.close()
    spi.close()


def say(s, topic, body):
    frame = struct.pack("<H", len(topic)) + topic.encode() + body
    s.sendall(struct.pack("<I", len(frame)) + frame)


def hear(s):
    n = struct.unpack("<I", s.recv(4, socket.MSG_WAITALL))[0]
    return fields(s.recv(n, socket.MSG_WAITALL))


def waiting(ns):
    return num(1, ns) + sub(41, b"")


def test_time_goes_on_across_a_chip_reset(rig):
    e, emu, _ = rig
    say(emu, "", num(1, 4_000_000) + sub(3, num(1, 10) + num(2, 1)))
    say(emu, "SIM/RESET", num(1, 0) + sub(9, b""))
    say(emu, "", num(1, 1_000_000) + sub(3, num(1, 10)))
    say(emu, "", waiting(5_500_000))                       # so the reset was at 4.5 ms, not at the last message's 4 ms
    e.drive("GPIO3", 1, at=0.012)
    e.run_for(0.010)
    assert fields(hear(emu)[40])[1] == 10_000_000
    assert e.clock == 0.010 and e.max_overshoot_s == 0
    assert e.read_gpio() == [("GPIO10", 1, 0.004), ("GPIO10", 0, 0.0055)]
    say(emu, "", waiting(15_500_000))
    e.run_for(0.010)
    drive = hear(emu)                                       # 12 ms on the board is 7.5 ms on the chip's new timeline
    assert drive[1] == 7_500_000 and fields(drive[6]) == {1: 3, 2: 1}


def test_i2c_reaches_the_strict_model(rig):
    e, emu, ee = rig

    def ask(ns, **t):
        e._message("", {1: ns, 7: num(1, 5) + sub(2, num(2, t.get("addr", 0x50)) + sub(3, t.get("w", b"")) + num(4, t.get("n", 0))
                                                  + num(5, t.get("more", 0)))})
        r = fields(hear(emu)[8])
        assert r[1] == 5 and r[4] == 1
        return r[2], r[3]

    assert ask(1_000_000, w=bytes([0, 0]) + bytes(range(40))) == (1, b"")
    assert ask(2_000_000) == (0, b"")                       # a probe within the 5 ms write cycle
    assert ask(6_100_000, w=b"\0\0", n=32) == (1, bytes(range(32)))
    assert ask(6_200_000, n=8, more=1) == (1, bytes(range(32, 40)))
    assert ask(6_300_000, addr=0x51) == (0, b"")            # nobody at this address


def test_spi_write_then_read_in_one_select(rig):
    e, emu, _ = rig
    e._select(18, 1, 0)
    e._message("", {1: 10, 7: num(1, 1) + sub(3, num(1, 2) + sub(3, b"\x9F"))})        # chip select low, no answer due
    e._message("", {1: 20, 7: num(1, 2) + sub(3, num(1, 2) + num(4, 3))})
    r = fields(hear(emu)[8])
    assert (r[1], r[3], r[4]) == (2, bytes.fromhex("EF4016"), 2)                      # W25Q32JV JEDEC ID


def test_spi_chip_select_of_the_controller(rig):
    """The controller's own chip select stands low from the driver's start: every transfer is a frame of its own."""
    e, emu, _ = rig

    def jedec(ns, level, slot=0):                           # command byte and answer in two transfers
        e._message("", {1: ns, 7: num(1, 1) + sub(3, num(1, 2) + num(2, slot) + sub(3, b"\x9F") + num(4, 4) + num(5, level << 18))})
        return fields(hear(emu)[8])[3][1:]

    def edge(ns, level):
        e._message("", {1: ns, 3: num(1, 18) + num(2, level)})

    jid = bytes.fromhex("EF4016")
    e._select(18, 1, 0)
    edge(5_000_000, 0)
    assert [jedec(t, 0) for t in (5_100_000, 5_200_000, 5_300_000)] == [jid] * 3
    e._message("SIM/RESET", {1: 0, 9: b""})
    edge(10, 1)                                             # the reset lets the pin go; the driver takes it again
    edge(5_000_000, 0)
    assert [jedec(t, 0) for t in (5_100_000, 5_200_000)] == [jid] * 2
    edge(5_400_000, 1)                                      # the device is removed and added again at once: ESP-IDF on the C6, 10 us before its transfer
    edge(5_600_000, 0)
    assert [jedec(t, 0) for t in (5_610_000, 5_620_000, 5_630_000)] == [jid] * 3
    e._message("SIM/RESET", {1: 0, 9: b""})
    edge(5_000_000, 1)                                      # twin: high first, so the firmware drives it
    edge(6_100_000, 0)
    assert jedec(6_110_000, 0) == jid
    assert jedec(6_200_000, 0) != jid                       # still the same frame, so no new command
    edge(7_000_000, 1)
    edge(207_000_000, 0)                                    # and after a long pause, some us before the transfer
    assert jedec(207_020_000, 0) == jid
    assert jedec(207_100_000, 0) != jid
    e._message("SIM/RESET", {1: 0, 9: b""})
    edge(10, 1)                                             # twin: never seen high, 13 us before, but in a slot from above: a GPIO
    edge(8_000_000, 0)
    assert jedec(8_013_000, 0, slot=4) == jid
    assert jedec(8_050_000, 0, slot=4) != jid
    edge(208_000_000, 1)                                    # the driver lets the pin go, and is installed again later
    edge(2_007_000_000, 0)
    assert [jedec(t, 0) for t in (2_007_100_000, 2_007_200_000)] == [jid] * 2
    edge(2_008_000_000, 1)                                  # twin: as long a pause of a GPIO, with a slow first transfer
    edge(4_008_000_000, 0)
    assert jedec(4_008_100_000, 0, slot=5) == jid
    assert jedec(4_008_200_000, 0, slot=5) != jid


def test_spi_full_duplex_keeps_the_length(rig):
    e, emu, _ = rig
    e._select(18, 1, 0)
    e._message("", {1: 10, 7: num(1, 3) + sub(3, num(1, 2) + sub(3, b"\x9F\0\0\0") + num(4, 4))})
    assert fields(hear(emu)[8])[3][1:] == bytes.fromhex("EF4016")


def test_uart_service_answers_at_the_next_stop(rig):
    e, emu, _ = rig

    class Service:
        lock, wire, sock = threading.RLock(), [], e._uart_out

        def on_bytes(self, data):
            self.sock.sendall(data.upper())

    e._uart = Service()
    for n in range(2):
        if not n:
            say(emu, "", num(1, 400_000) + sub(10, num(1, 1) + sub(2, b"at")))
        say(emu, "", waiting((n + 1) * 1_000_000))
    e.run_for(0.002)
    heard = [hear(emu) for _ in range(3)]
    assert [fields(m[40])[1] for m in (heard[0], heard[2])] == [1_000_000] * 2   # stops 1 ms apart
    assert heard[1][1] == 1_000_000 and fields(heard[1][11])[1] == b"AT"
    e._uart = None


def test_can_frames_both_ways(rig):
    from simora.services.can import CanBus
    e, emu, _ = rig
    e._can = bus = CanBus(lambda: 0.0, {"replies": [{"when": 0x7E0, "send": {"id": 0x7E8, "data": [4, 5]}}]})
    assert not bus.send({"id": 1})                          # the controller is not on the bus yet
    e._message("", {1: 10, 46: num(1, 5) + num(3, 1)})      # TwaiBus online
    e._message("", {1: 20, 47: sub(1, num(1, 0x7E0) + sub(7, b"\x01\x02")) + num(2, 1)})
    e._chip = 1000
    e._serve_can()
    m = hear(emu)
    assert m[1] == 1000 and fields(fields(m[48])[1]) == {1: 0x7E8, 2: 0, 3: 0, 7: b"\x04\x05"}
    assert [(f["dir"], f["id"], f["data"]) for f in bus.frames[1:]] == [("rx", 0x7E0, [1, 2]), ("tx", 0x7E8, [4, 5])]
    e._message("", {1: 30, 46: num(1, 5)})                  # bus-off or a reset
    assert not bus.send({"id": 1})
    bus.close()
    e._can = None
    for wire in (struct.pack("<IB3x8s", 0x1ABCDE | 1 << 31, 3, b"abc"), struct.pack("<IB3x8s", 0x123 | 1 << 30, 4, b"")):   # 29-bit id, remote
        assert can_bytes(can_frame(wire)) == wire


def test_wifi_and_ble_boards(tmp_path):
    def problems(board, services, steps=()):
        (tmp_path / "s.yaml").write_text(yaml.safe_dump({"board": dict(BOARD, name="b", **board), "firmware": __file__, "services": services,
                                                         "steps": list(steps) or [{"expect": {"uart": "x", "within": "1s"}}]}))
        return "\n".join(map(str, check(tmp_path / "s.yaml")[2]))
    net = {"network": "user"}
    assert problems(net, {"mqtt": {}, "ble": {}}) == problems(dict(net, wifi={"ssid": "home"}), {}) == ""
    assert "need an ESP32 board with network" in problems({}, {"mqtt": {}})
    assert "access point cannot be switched off" in problems(net, {"mqtt": {}}, [{"link": "down"}])
    assert "board.wifi" in problems({"wifi": {"ssid": "home"}}, {})


def test_the_network_namespace_carries_services_datagrams_and_requests(tmp_path):
    """The command is a small program at the emulator's place: it reaches the services at their guest addresses and nothing else."""
    host = socket.create_server(("127.0.0.1", 0))
    free = socket.create_server(("127.0.0.1", 0))
    served = free.getsockname()[1]
    free.close()
    program = f"""
import socket
c = socket.create_connection(("10.0.2.100", 1883), 5); c.sendall(b"hello"); print(c.recv(9).decode())
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(5); u.sendto(b"ntp", ("10.0.2.100", 123)); print(u.recv(9).decode())
print(open("/etc/resolv.conf").read().strip())
s = socket.create_server(("127.0.0.1", {served})); print("up", flush=True)
a, _ = s.accept(); a.sendall(a.recv(9).upper()); a.close()
try: socket.create_connection(("192.0.2.1", 80), 2)
except OSError as e: print("no way out")
"""
    (tmp_path / "resolv.conf").write_text("nameserver 10.0.2.100\n")
    try:
        net = NetNs([sys.executable, "-c", program], "10.0.2.100", {1883: host.getsockname()[1]}, {123: lambda d: d[::-1]}, [served],
                    str(tmp_path / "resolv.conf"), stdout=subprocess.PIPE, text=True)
    except OSError as e:
        pytest.skip(str(e))   # a system that forbids user namespaces
    a, _ = host.accept()
    assert a.recv(9) == b"hello"
    a.sendall(b"broker")
    out = net.proc.stdout
    assert [out.readline().strip() for _ in range(4)] == ["broker", "ptn", "nameserver 10.0.2.100", "up"]
    with socket.create_connection(("127.0.0.1", served), 5) as c:
        c.sendall(b"get")
        assert c.recv(9) == b"GET"
    assert out.readline().strip() == "no way out"
    net.proc.wait(timeout=10)
    net.close()
    host.close()


def test_the_app_goes_where_the_partition_table_says():
    from simora.engines.qemu import app_offset
    row = lambda kind, part, offset: struct.pack("<HBBII16sI", 0x50AA, kind, part, offset, 0x1000, b"", 0)
    assert app_offset(row(1, 2, 0x9000) + row(0, 0x10, 0x20000) + row(0, 0, 0x50000) + b"\xff" * 32) == 0x50000   # factory first
    assert app_offset(row(0, 0x11, 0x1D0000) + row(0, 0x10, 0x20000) + b"\xff" * 32) == 0x20000
    assert app_offset(b"\xff" * 96) == 0x10000


def test_emulator_gone(rig):
    e, emu, _ = rig
    emu.close()
    with pytest.raises((EngineError, OSError)):
        e.run_for(0.001)


def test_the_level_where_a_grant_ends_is_no_edge_of_a_waveform(rig):
    e, _, _ = rig
    e._granted = 1000
    e._message("", {1: 900, 3: num(1, 10) + num(2, 1)})   # a pin's own change
    e._message("", {1: 1000, 3: num(1, 11) + num(2, 1)})   # at the end of the grant, no waveform: kept
    e._message("", {1: 920, 15: num(1, 10) + num(2, 0)})   # a run of edges starts
    e._message("", {1: 1000, 3: num(1, 10) + num(2, 1)})   # the level inside it
    assert [(p, lv) for p, lv, _ in e.read_gpio()] == [("GPIO10", 1), ("GPIO10", 0), ("GPIO11", 1)]


def test_a_waveform_wins_over_a_level_told_inside_it(rig):
    """The ESP32-C5's emulator tells an old level just before the run that has the edge."""
    e, _, _ = rig
    e._granted = 10_000
    e._message("", {1: 100, 3: num(1, 10) + num(2, 1)})     # before the run: stays
    e._message("", {1: 1020, 3: num(1, 10) + num(2, 0)})    # 20 ns after the rise, still the old level
    e._message("", {1: 1020, 3: num(1, 11) + num(2, 1)})    # another pin: stays
    e._message("", {1: 1000, 15: num(1, 10) + num(2, 1) + sub(3, varint(900))})
    assert [(p, lv) for p, lv, _ in e.read_gpio()] == [("GPIO10", 1), ("GPIO10", 1), ("GPIO11", 1), ("GPIO10", 0)]


def test_a_message_that_comes_in_pieces_is_read_whole():
    ours, theirs = socket.socketpair()
    ours.settimeout(5)   # as in _connect: with a timeout the system's own MSG_WAITALL does not wait
    body = struct.pack("<H", 3) + b"SIM" + num(1, 7)
    frame = struct.pack("<I", len(body)) + body
    emu = EspEmu.__new__(EspEmu)
    emu.sock = ours

    def send():
        for piece in (frame[:2], frame[2:7], frame[7:]):
            theirs.sendall(piece)
            time.sleep(0.05)
        theirs.close()
    threading.Thread(target=send).start()
    assert emu._recv() == ("SIM", {1: 7})
    emu.proc = type("P", (), {"poll": lambda self: 3})()
    with pytest.raises(EngineError, match="exit code 3"):
        emu._recv()


def test_the_c5_has_its_own_pins_and_adc_pads():
    """Data sheet of the ESP32-C5, table 2-1: ADC1_CH0 is GPIO1, there is no GPIO29."""
    from simora.engines.espemu import adc_channel
    from simora.pins import fits
    assert [adc_channel("esp32c5", n) for n in (0, 1, 6, 7)] == [None, 0, 5, None]
    assert [adc_channel("esp32c6", n) for n in (0, 6, 7)] == [0, 6, None]
    assert [fits(p, {"engine": "esp-emu", "machine": m}) for m in ("esp32c5", "esp32c6") for p in ("GPIO28", "GPIO29", "GPIO30", "GPIO31")] \
        == [True, False, False, False, True, True, True, False]
    assert _esp_emu(dict(BOARD, machine="esp32c5"), {}) == _esp_emu(BOARD, {})


def test_free_pins_are_claimed_once_every_parts_select_is_a_gpio():
    e, said = EspEmu.__new__(EspEmu), []
    e.spi, e._taken, e._falls = {2: (None, [10, 3], [])}, {10, 3, 6, 7, 2}, {10: 5, 8: 4, 9: 1, 6: 9}
    e._by_gpio, e._asked_free, e._register = {10}, set(), said.append
    e._ask_free()
    assert said == []                  # nothing is known of GPIO3: it may be the unit's own
    e._by_gpio.add(3)
    e._ask_free()
    e._ask_free()
    assert said == [[8]]               # once; GPIO9 fell a single time, the others are the bus and its parts
    e._unowned = {}
    link = type("L", (), {"tell": lambda *a: None})()
    e.spi, e._level = {2: (link, [10, 3], [])}, {10: 1, 3: 1}
    assert e._spi({1: 2, 3: b"\x9f", 4: 1, 5: 0x7FFFFFFF & ~(1 << 8)}, 0) == b"\xff"   # GPIO8 is low, no part's select: nobody answers
    assert e._unowned == {"spi2": [1, {8: (1, 1, 4)}]}


def test_a_select_of_the_unit_itself_comes_from_the_pin_matrix(monkeypatch):
    from simora.engines import espemu
    from simora.runexpect import spi_notes
    e = EspEmu.__new__(EspEmu)
    e._board, e._spi_buses, e._taken, e._unowned = {"machine": "esp32c5"}, {"spi2"}, {6, 7, 2, 11}, {}
    monkeypatch.setattr(espemu, "pin_uses", lambda *a: {"GPIO6": "SPI2 SCK", "GPIO10": "SPI2 CS", "GPIO11": "SPI2 CS", "GPIO4": "output"})
    assert e.spi_nobody() == {"spi2": (0, {"GPIO10": (0, 0)})}   # GPIO11 is a part's
    assert "lets the unit drive GPIO10 as a chip select and no part is there" in spi_notes(e.spi_nobody(), {"GPIO11"}, {"spi2"})[0]
    e._unowned = {"spi2": [4, {}]}
    assert e.spi_nobody() == {"spi2": (4, {"GPIO10": (4, 1)})}
