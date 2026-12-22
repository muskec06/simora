# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The Quectel modem model (S3-11a) driven byte by byte, as a firmware would."""
import socket
import threading

import pytest

from simora.services import GUEST_IP
from simora.services.cellmodem import QuectelModem


class Modem(QuectelModem):
    def __init__(self, spec=None, **kw):
        self.out = bytearray()
        self.t = 0.0
        super().__init__(lambda: self.t, {"uart": 2, **(spec or {})}, **kw)

    def send(self, data: bytes):
        self.out += data

    def at(self, line: str) -> str:
        self.out.clear()
        self.on_bytes((line + "\r").encode())
        return self.out.decode(errors="replace")

    def run(self, until: float, step: float = 0.05) -> str:
        self.out.clear()
        while self.t < until:
            self.t = round(self.t + step, 3)
            self.tick(self.t)
        return self.out.decode(errors="replace")


def test_factory_defaults_echo_on_and_numeric_cme():
    m = Modem({"sim": "absent"})
    assert m.at("AT") == "AT\r\r\nOK\r\n"                       # ATE1: the command comes back first
    assert m.at("ATE0").startswith("ATE0\r")
    assert m.at("AT") == "\r\nOK\r\n"
    assert m.at("AT+CPIN?") == "\r\n+CME ERROR: 10\r\n"         # CMEE=1 by default
    m.at("AT+CMEE=2")
    assert m.at("AT+CPIN?") == "\r\n+CME ERROR: SIM not inserted\r\n"
    m.at("AT+CMEE=0")
    assert m.at("AT+CPIN?") == "\r\nERROR\r\n"


def test_ati_names_the_family():
    m = Modem({"family": "ec200u"})
    assert "RDY" in m.out.decode()                              # the EC200U announces power-up
    m.at("ATE0")
    assert m.at("ATI").startswith("\r\nQuectel\r\nEC200U\r\nRevision: EC200U")
    assert Modem().out == b""                                   # EG91xN: no power-up URC is documented
    with pytest.raises(ValueError):
        Modem({"family": "bg96"})


def test_registration_takes_time_and_reports_urcs():
    m = Modem({"register_s": 2.0})
    m.at("ATE0")
    m.at("AT+CEREG=1")
    assert m.at("AT+CEREG?") == "\r\n+CEREG: 1,2\r\n\r\nOK\r\n"  # searching
    assert "+CEREG: 1" not in m.run(1.9)
    assert "\r\n+CEREG: 1\r\n" in m.run(2.1)
    assert m.at("AT+CREG?") == "\r\n+CREG: 0,1\r\n\r\nOK\r\n"   # no URC on CREG (n=0), state still readable
    assert m.at("AT+CSQ") == "\r\n+CSQ: 20,99\r\n\r\nOK\r\n"


def test_pin_locked_sim_registers_after_the_pin():
    m = Modem({"sim": "pin", "pin": "4321", "register_s": 1})
    m.at("ATE0")
    assert m.at("AT+CPIN?") == "\r\n+CPIN: SIM PIN\r\n\r\nOK\r\n"
    m.run(3)
    assert m.at("AT+CREG?").startswith("\r\n+CREG: 0,0")       # locked: not even searching
    assert m.at('AT+CPIN="0000"') == "\r\n+CME ERROR: 16\r\n"
    assert "+CPIN: READY" in m.at('AT+CPIN="4321"')
    m.run(4.1)
    assert m.at("AT+CREG?").startswith("\r\n+CREG: 0,1")


def test_pdp_needs_registration_and_the_right_apn():
    m = Modem({"apn": "internet", "register_s": 1})
    m.at("ATE0")
    m.at('AT+QICSGP=1,1,"wrong","","",1')
    assert m.at("AT+QIACT=1") == "\r\nERROR\r\n"                # not registered yet
    m.run(1.1)
    assert m.at("AT+QIACT=1") == "\r\nERROR\r\n"                # registered, wrong APN
    assert "561" in m.at("AT+QIGETERROR")
    m.at('AT+QICSGP=1,1,"internet","","",1')
    assert m.at("AT+QIACT=1") == "\r\nOK\r\n"
    assert m.at("AT+QIACT?") == '\r\n+QIACT: 1,1,1,"10.64.0.2"\r\n\r\nOK\r\n'


class Echo:
    """A scenario service on the host: answers each chunk with "re:" + chunk, or closes after the first."""
    def __init__(self, close_after=False):
        self.ls = socket.socket()
        self.ls.bind(("127.0.0.1", 0))
        self.ls.listen(1)
        self.port = self.ls.getsockname()[1]
        self.got = bytearray()
        threading.Thread(target=self._serve, args=(close_after,), daemon=True).start()

    def _serve(self, close_after):
        c, _ = self.ls.accept()
        while True:
            d = c.recv(4096)
            if not d:
                break
            self.got += d
            c.sendall(b"re:" + d)
            if close_after:
                c.close()
                break


def online(mode=0, close_after=False, names=None):
    srv = Echo(close_after)
    m = Modem({"register_s": 0.1}, tcp_targets={(GUEST_IP, 80): ("127.0.0.1", srv.port)}, names=names)
    m.at("ATE0")
    m.run(0.2)
    m.at('AT+QICSGP=1,1,"internet","","",1')
    m.at("AT+QIACT=1")
    return m, srv


def wait_rx(m, sock, n):
    for _ in range(200):
        with m.lock:
            if len(m.sockets[sock].rx) >= n or m.sockets[sock].read_rx >= n:
                return
        threading.Event().wait(0.01)


def test_tcp_buffer_mode_send_urc_and_read():
    m, srv = online(mode=0)
    assert m.at('AT+QIOPEN=1,0,"TCP","api.example.com",80,0,0') == "\r\nOK\r\n"
    assert "+QIOPEN" not in m.out.decode()                       # the result follows the OK
    assert "\r\n+QIOPEN: 0,0\r\n" in m.run(0.5)
    assert m.at("AT+QISEND=0,5") == "\r\n>"                     # EG91xN note 2.3.1 formatcfg 0
    m.out.clear()
    m.on_bytes(b"hello")
    assert m.out.decode() == "hello\r\nSEND OK\r\n"              # QISDE=1: the data is echoed
    wait_rx(m, 0, 8)
    out = m.run(0.6)
    assert out == '\r\n+QIURC: "recv",0\r\n'
    assert m.run(0.8) == ""                                      # one URC until the buffer is emptied
    assert m.at("AT+QIRD=0,1500") == "\r\n+QIRD: 8\r\nre:hello\r\n\r\nOK\r\n"
    assert m.at("AT+QIRD=0,1500") == "\r\n+QIRD: 0\r\n\r\nOK\r\n"
    assert m.at("AT+QIRD=0,0") == "\r\n+QIRD: 8,8,0\r\n\r\nOK\r\n"
    assert m.at("AT+QISEND=0,0") == "\r\n+QISEND: 5,5,0\r\n\r\nOK\r\n"
    assert bytes(srv.got) == b"hello"
    assert m.at("AT+QICLOSE=0") == "\r\nOK\r\n"
    assert m.at("AT+QISTATE") == "\r\nOK\r\n"


def test_tcp_direct_push_and_peer_close():
    m, srv = online(close_after=True)
    m.at("AT+QISDE=0")
    m.at('AT+QIOPEN=1,1,"TCP","10.0.2.100",80,0,1')
    m.run(0.5)
    m.at("AT+QISEND=1,3")
    m.out.clear()
    m.on_bytes(b"abc")
    assert m.out.decode() == "\r\nSEND OK\r\n"                   # QISDE=0: no echo of the data
    wait_rx(m, 1, 6)
    for _ in range(100):
        threading.Event().wait(0.01)
        with m.lock:
            if getattr(m.sockets[1], "closed_by_peer", False):
                break
    out = m.run(0.7)
    assert out == '\r\n+QIURC: "recv",1,6\r\nre:abc\r\n+QIURC: "closed",1\r\n'
    assert '+QISTATE: 1,"TCP","10.0.2.100",80,0,4,1,0,1,"uart1"' in m.at("AT+QISTATE")


def test_open_errors_come_as_urc():
    m, srv = online(names=["api.example.com"])
    m.at('AT+QIOPEN=1,0,"TCP","other.example.com",80,0,0')
    assert "+QIOPEN: 0,565" in m.run(0.5)                        # DNS parse failed
    m.at('AT+QIOPEN=1,0,"TCP","api.example.com",8080,0,0')
    assert "+QIOPEN: 0,566" in m.run(0.8)                        # nothing listens there
    m.at('AT+QIOPEN=1,0,"TCP","api.example.com",80,0,0')
    m.run(1.1)
    assert m.at('AT+QIOPEN=1,0,"TCP","api.example.com",80,0,0') == "\r\nERROR\r\n"   # id in use
    assert "563" in m.at("AT+QIGETERROR")


def test_dns_lookup_urcs():
    m, _ = online(names=["api.example.com"])
    assert m.at('AT+QIDNSGIP=1,"api.example.com"') == "\r\nOK\r\n"
    assert m.run(0.5) == f'\r\n+QIURC: "dnsgip",0,1,600\r\n\r\n+QIURC: "dnsgip","{GUEST_IP}"\r\n'
    m.at('AT+QIDNSGIP=1,"nope.example.com"')
    assert '"dnsgip",565' in m.run(0.8)


def test_network_loss_closes_everything_and_comes_back():
    m, srv = online()
    m.at("AT+CEREG=1")
    m.at('AT+QIOPEN=1,0,"TCP","x",80,0,0')
    m.run(0.5)
    m.out.clear()
    m.set(network="none")
    out = m.out.decode()
    assert '+QIURC: "closed",0' in out and '+QIURC: "pdpdeact",1' in out and "+CEREG: 0" in out
    assert m.at("AT+QIACT?") == "\r\nOK\r\n"
    assert m.at("AT+CSQ") == "\r\n+CSQ: 99,99\r\n\r\nOK\r\n"
    m.set(network="home")
    assert "+CEREG: 1" in m.run(1.0)
    assert m.at("AT+QIACT=1") == "\r\nOK\r\n"
    with pytest.raises(ValueError):
        m.set(nope=1)


def test_unmodelled_commands_are_refused_and_logged():
    m = Modem()
    m.at("ATE0")
    assert m.at("AT+QHTTPGET=80") == "\r\nERROR\r\n"
    assert any(e["kind"] == "note" and "QHTTPGET" in e["text"] for e in m.events)
    assert m.at("AT+CREG=?") == "\r\nOK\r\n"


def test_family_differences_from_the_two_tcpip_notes():
    m, _ = online()
    m.at('AT+QIOPEN=1,0,"TCP","x",80,0,0')
    m.run(0.5)
    m.at('AT+QICFG="formatcfg",1')
    assert m.at('AT+QICFG="formatcfg"') == '\r\n+QICFG: "formatcfg",1\r\n\r\nOK\r\n'
    assert m.at("AT+QISEND=0,2") == "\r\n>\r\n"
    m.on_bytes(b"hi")
    m.set(network="none")
    m.at("AT+QIACT=1")
    assert m.at("AT+QIGETERROR") == "\r\n+QIGETERROR: 561,Activate PDP context failed\r\n\r\nOK\r\n"
    u = Modem({"family": "ec200u", "network": "none"})
    u.at("ATE0")
    u.at("AT+QIACT=1")
    assert "561,PDP Context opening failed" in u.at("AT+QIGETERROR")
    assert u.at('AT+QICFG="formatcfg"') == "\r\nOK\r\n"   # not in the EC200U note: accepted, nothing kept


from simora.services.mqtt import MqttBroker   # noqa: E402


def mqtt_online(spec=None):
    broker = MqttBroker(lambda: 0.0)
    m = Modem({"register_s": 0.1, **(spec or {})}, tcp_targets={(GUEST_IP, 1883): ("127.0.0.1", broker.port)})
    m.at("ATE0")
    m.run(0.2)
    m.at('AT+QICSGP=1,1,"internet","","",1')
    m.at("AT+QIACT=1")
    return m, broker


def settle(m, until, want):
    """Run virtual time until the output has `want` (the broker answers on its own thread)."""
    out = ""
    for _ in range(100):
        out += m.run(until)
        if want in out:
            return out
        until = round(until + 0.1, 3)
        threading.Event().wait(0.01)
    return out


def test_mqtt_open_connect_publish_subscribe_receive():
    m, broker = mqtt_online()
    assert m.at('AT+QMTCFG="version",0') == '\r\n+QMTCFG: "version",3\r\n\r\nOK\r\n'   # default MQTT 3.1
    assert m.at('AT+QMTOPEN=0,"broker.example.com",1883') == "\r\nOK\r\n"
    assert "+QMTOPEN: 0,0" in m.run(0.5)
    assert m.at("AT+QMTOPEN?") == '\r\n+QMTOPEN: 0,"broker.example.com",1883\r\n\r\nOK\r\n'
    assert m.at('AT+QMTCONN=0,"dev1"') == "\r\nOK\r\n"
    assert "\r\n+QMTCONN: 0,0,0\r\n" in settle(m, 0.7, "+QMTCONN")
    assert broker.connects[-1] == {"at_s": 0.0, "client": "dev1", "protocol": "MQIsdp", "level": 3}
    m.at('AT+QMTSUB=0,1,"cmd/#",1')
    assert "\r\n+QMTSUB: 0,1,0,1\r\n" in settle(m, 1.0, "+QMTSUB")
    assert m.at('AT+QMTPUBEX=0,0,0,0,"tele/t",4') == "\r\n>"
    m.out.clear()
    m.on_bytes(b"21.5")
    assert m.out.decode() == "\r\nOK\r\n"                     # no echo of the payload
    assert "+QMTPUBEX: 0,0,0" in m.run(m.t + 0.5)
    for _ in range(100):
        if broker.messages:
            break
        threading.Event().wait(0.01)
    assert broker.messages[-1]["topic"] == "tele/t" and broker.messages[-1]["payload"] == "21.5"
    m.at('AT+QMTPUBEX=0,7,1,0,"tele/t",2')
    m.on_bytes(b"ok")
    assert "+QMTPUBEX: 0,7,0" in settle(m, 1.8, "+QMTPUBEX: 0,7")   # QoS 1: after the broker's PUBACK
    broker.publish("cmd/led", "on")
    assert '\r\n+QMTRECV: 0,0,"cmd/led","on"\r\n' in settle(m, 2.0, "+QMTRECV")
    m.at('AT+QMTUNS=0,2,"cmd/#"')
    assert "+QMTUNS: 0,2,0" in settle(m, 2.5, "+QMTUNS")
    assert m.at("AT+QMTDISC=0") == "\r\nOK\r\n"
    assert "+QMTDISC: 0,0" in m.run(m.t + 0.5)


def test_mqtt_buffer_mode_and_v311():
    m, broker = mqtt_online()
    m.at('AT+QMTCFG="recv/mode",2,1,1')
    m.at('AT+QMTCFG="version",2,4')
    m.at('AT+QMTOPEN=2,"b",1883')
    m.run(0.5)
    m.at('AT+QMTCONN=2,"dev2","user","pass"')
    settle(m, 0.7, "+QMTCONN")
    assert broker.connects[-1]["protocol"] == "MQTT" and broker.connects[-1]["level"] == 4
    assert m.at('AT+QMTCFG="version",2,3') == "\r\nERROR\r\n"      # not while the connection is up
    m.at('AT+QMTSUB=2,5,"a",0')
    settle(m, 1.0, "+QMTSUB")
    broker.publish("a", "xyz")
    assert '\r\n+QMTRECV: 2,0,3\r\n' in settle(m, 1.2, "+QMTRECV")   # stored in slot 0, length shown
    assert m.at("AT+QMTRECV?") == "\r\n+QMTRECV: 2,1,0,0,0,0\r\n\r\nOK\r\n"
    assert m.at("AT+QMTRECV=2,0") == '\r\n+QMTRECV: 2,0,"a",3,"xyz"\r\n\r\nOK\r\n'
    assert m.at("AT+QMTRECV?") == "\r\n+QMTRECV: 2,0,0,0,0,0\r\n\r\nOK\r\n"


def test_mqtt_open_results_and_network_loss():
    m, broker = mqtt_online()
    m.at('AT+QMTOPEN=0,"b",1884')
    assert "+QMTOPEN: 0,5" in m.run(0.5)                         # nothing listens there
    assert m.at('AT+QMTCONN=0,"x"') == "\r\nERROR\r\n"           # not opened
    m.at('AT+QMTOPEN=0,"b",1883')
    m.run(0.8)
    m.at('AT+QMTOPEN=0,"b",1883')
    assert "+QMTOPEN: 0,2" in m.run(1.1)                         # identifier occupied
    m.at('AT+QMTCONN=0,"x"')
    settle(m, 1.3, "+QMTCONN")
    assert m.at('AT+QMTPUBEX=0,1,2,0,"t",1') == "\r\nERROR\r\n"   # QoS 2 is not modelled
    m.out.clear()
    m.set(network="none")
    assert "+QMTSTAT: 0,1" in m.out.decode()
    m.at("AT+QIDEACT=1")
    m.at('AT+QMTOPEN=1,"b",1883')
    assert "+QMTOPEN: 1,3" in m.run(m.t + 0.3)                         # no PDP context


def test_dropped_flows_are_silent_for_qos0_and_time_out_for_qos1():
    m, broker = mqtt_online()
    m.at('AT+QMTOPEN=0,"b",1883')
    m.run(0.5)
    m.at('AT+QMTCONN=0,"dev"')
    settle(m, 0.7, "+QMTCONN")
    n_before = len(broker.messages)
    m.set(drop_flows=True)
    m.at('AT+QMTPUBEX=0,0,0,0,"t",1')
    m.on_bytes(b"x")
    out = m.run(m.t + 1.3)
    assert "+QMTPUBEX: 0,0,0" in out                         # QoS 0: "sent", nothing arrives, nothing is said
    threading.Event().wait(0.1)
    assert len(broker.messages) == n_before
    m.at('AT+QMTPUBEX=0,9,1,0,"t",1')
    m.on_bytes(b"y")
    t0 = m.t
    assert "+QMTPUBEX: 0,9" not in m.run(t0 + 19.5, step=0.5)
    out = m.run(t0 + 20.5, step=0.5)
    assert "+QMTPUBEX: 0,9,2" in out and "+QMTPUBEX: 0,9,1" not in out   # 5 s x (1 + 3 retries), notice off
    assert m.at("AT+QMTCONN?") == "\r\n+QMTCONN: 0,3\r\n\r\nOK\r\n"      # the module still calls it connected
    assert m.at('AT+QMTOPEN=1,"b",1883') == "\r\nOK\r\n"                 # a new connection works
    assert "+QMTOPEN: 1,0" in m.run(t0 + 21.0)


def test_dropped_flow_keepalive_ends_in_qmtstat_2():
    m, broker = mqtt_online()
    m.at('AT+QMTCFG="keepalive",0,10')
    m.at('AT+QMTCFG="timeout",0,2,1,1')
    assert m.at('AT+QMTCFG="timeout",0') == '\r\n+QMTCFG: "timeout",2,1,1\r\n\r\nOK\r\n'
    m.at('AT+QMTOPEN=0,"b",1883')
    m.run(0.5)
    m.at('AT+QMTCONN=0,"dev"')
    settle(m, 0.7, "+QMTCONN")
    t0 = m.t
    m.set(drop_flows=True)
    out = m.run(t0 + 11.0, step=0.25)                          # no packet for 10 s: PINGREQ, 2 s, given up
    assert "+QMTSTAT: 0,2" not in out
    out = m.run(t0 + 13.0, step=0.25)
    assert "\r\n+QMTSTAT: 0,2\r\n" in out
    assert m.at("AT+QMTCONN?") == "\r\nOK\r\n"


def test_dropped_tcp_socket_shows_unacked_bytes():
    m, srv = online()
    m.at('AT+QIOPEN=1,0,"TCP","x",80,0,0')
    m.run(0.5)
    m.at("AT+QISEND=0,2")
    m.on_bytes(b"ab")
    wait_rx(m, 0, 5)
    m.run(0.6)
    m.at("AT+QIRD=0,100")
    m.set(drop_flows=True)
    m.at("AT+QISEND=0,3")
    m.on_bytes(b"cde")
    assert m.at("AT+QISEND=0,0") == "\r\n+QISEND: 5,2,3\r\n\r\nOK\r\n"   # 3 bytes never acknowledged
    threading.Event().wait(0.1)
    assert bytes(srv.got) == b"ab"
    assert '+QISTATE: 0,"TCP","x",80,0,2' in m.at("AT+QISTATE")         # still "connected"



def tls_online(files=(), tls=None):
    srv = Echo()
    broker = MqttBroker(lambda: 0.0)
    m = Modem({"register_s": 0.1, "files": list(files), "tls": tls or {}},
              tcp_targets={(GUEST_IP, 80): ("127.0.0.1", srv.port), (GUEST_IP, 1883): ("127.0.0.1", broker.port)})
    m.at("ATE0")
    m.run(0.2)
    m.at('AT+QICSGP=1,1,"internet","","",1')
    m.at("AT+QIACT=1")
    return m, srv, broker


def test_ssl_socket_defaults_send_and_receive():
    m, srv, _ = tls_online()
    assert m.at('AT+QSSLCFG="seclevel",2') == '\r\n+QSSLCFG: "seclevel",2,0\r\n\r\nOK\r\n'      # no authentication
    assert m.at('AT+QSSLCFG="sslversion",2') == '\r\n+QSSLCFG: "sslversion",2,4\r\n\r\nOK\r\n'  # all versions
    assert m.at('AT+QSSLOPEN=1,2,4,"api.example.com",443,0') == "\r\nOK\r\n"
    assert "\r\n+QSSLOPEN: 4,0\r\n" in m.run(0.5)
    assert m.at("AT+QSSLSEND=4,3") == "\r\n>"
    m.out.clear()
    m.on_bytes(b"abc")
    assert m.out.decode() == "\r\nSEND OK\r\n"
    wait_rx(m, 4, 6)
    assert m.run(0.7) == '\r\n+QSSLURC: "recv",4\r\n'
    assert m.at("AT+QSSLRECV=4,100") == "\r\n+QSSLRECV: 6\r\nre:abc\r\n\r\nOK\r\n"
    assert m.at("AT+QSSLRECV=4,100") == "\r\n+QSSLRECV: 0\r\n\r\nOK\r\n"
    assert '+QSSLSTATE: 4,"SSLClient","api.example.com",443,0,2,1,0,0,"uart1",2' in m.at("AT+QSSLSTATE")
    assert m.at("AT+QISTATE").startswith('\r\n+QISTATE: 4')        # one socket pool
    assert m.at("AT+QSSLCLOSE=4") == "\r\nOK\r\n"
    assert m.at("AT+QSSLSTATE") == "\r\nOK\r\n"


def test_tls_and_plain_ports_do_not_mix():
    m, _, _ = tls_online()
    m.at('AT+QIOPEN=1,0,"TCP","h",443,0,0')
    assert "+QIOPEN: 0,566" in m.run(0.5)                            # nothing plain listens on 443
    m.at('AT+QSSLOPEN=1,0,1,"h",80,0')
    assert "+QSSLOPEN: 1,579" in m.run(0.8)                          # the server on 80 does not speak TLS
    assert "579" in m.at("AT+QIGETERROR")


def test_server_authentication_needs_the_right_ca_file():
    m, _, _ = tls_online(files=["UFS:ca.pem", "UFS:other.pem"], tls={"ca": "UFS:ca.pem"})
    m.at('AT+QSSLCFG="seclevel",1,1')
    m.at('AT+QSSLOPEN=1,1,0,"h",443,0')
    assert "+QSSLOPEN: 0,579" in m.run(0.5)                          # no CA set
    m.at('AT+QSSLCFG="cacert",1,"UFS:missing.pem"')
    m.at('AT+QSSLOPEN=1,1,0,"h",443,0')
    assert "+QSSLOPEN: 0,579" in m.run(0.8)                          # not in the file system
    m.at('AT+QSSLCFG="cacert",1,"UFS:other.pem"')
    m.at('AT+QSSLOPEN=1,1,0,"h",443,0')
    assert "+QSSLOPEN: 0,579" in m.run(1.1)                          # does not verify this server
    assert any("does not verify the server" in e["text"] for e in m.events)
    m.at('AT+QSSLCFG="cacert",1,"UFS:ca.pem"')
    assert m.at('AT+QSSLCFG="cacert",1') == '\r\n+QSSLCFG: "cacert",1,"UFS:ca.pem"\r\n\r\nOK\r\n'
    m.at('AT+QSSLOPEN=1,1,0,"h",443,0')
    assert "+QSSLOPEN: 0,0" in m.run(1.4)
    m.at('AT+QSSLCFG="sslversion",1,2')                              # TLS 1.1: the server takes 1.2
    m.at('AT+QSSLOPEN=1,1,1,"h",443,0')
    assert "+QSSLOPEN: 1,579" in m.run(1.7)


def test_mqtt_over_tls_with_client_certificates():
    files = ["UFS:ca.pem", "UFS:dev.crt", "UFS:dev.key"]
    m, _, broker = tls_online(files=files, tls={"ca": "UFS:ca.pem", "client_auth": True})
    m.at('AT+QMTCFG="ssl",0,1,2')
    assert m.at('AT+QMTCFG="ssl",0') == '\r\n+QMTCFG: "ssl",1,2\r\n\r\nOK\r\n'
    m.at('AT+QSSLCFG="seclevel",2,1')
    m.at('AT+QSSLCFG="cacert",2,"UFS:ca.pem"')
    m.at('AT+QMTOPEN=0,"iot.example.com",8883')
    assert "+QMTOPEN: 0,5" in m.run(0.5)                             # the server wants a client certificate
    m.at('AT+QSSLCFG="seclevel",2,2')
    m.at('AT+QSSLCFG="clientcert",2,"UFS:dev.crt"')
    m.at('AT+QSSLCFG="clientkey",2,"UFS:dev.key"')
    m.at('AT+QMTOPEN=0,"iot.example.com",1883')
    assert "+QMTOPEN: 0,5" in m.run(0.8)                             # TLS to the plain broker port
    m.at('AT+QMTOPEN=0,"iot.example.com",8883')
    assert "+QMTOPEN: 0,0" in m.run(1.1)
    m.at('AT+QMTCONN=0,"dev"')
    assert "+QMTCONN: 0,0,0" in settle(m, 1.3, "+QMTCONN")
    assert broker.connects[-1]["client"] == "dev"
