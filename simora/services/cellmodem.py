"""A Quectel LTE modem on a UART (S3-11): the runner plays the module a firmware's AT driver talks to.

Scenario:
    services:
      modem:
        uart: 2                    # the device's UART (ESP32 UART1/2, STM32 USART1/2/6)
        family: eg91xn             # eg91xn (EG915N, EC200N/A) or ec200u (EC200U, EG915U); default eg91xn
        sim: ready                 # ready | absent | pin (then pin: "1234")
        network: home              # home | roaming | denied | none
        register_s: 2.0            # virtual seconds from power-up (or a network return) to registration
        csq: 20                    # AT+CSQ rssi, 0..31 or 99
        apn: internet              # the APN the network accepts (absent: any)
    steps:
      - modem: {network: none}     # coverage lost: registration searching, PDP deactivated, sockets closed
      - modem: {network: home}
      - modem: {drop_flows: true}  # the carrier's NAT forgets every open connection: they stay "open" in the
                                   # module but carry nothing, without a URC; new connections work
      - expect: {modem: {sent: 'AT\\+QIOPEN'}}     # a command line from the firmware matching this

Sources (docs/modem.md): the EG91xN AT Commands Manual V1.5 for the general commands and the factory defaults
(ATE1, AT+CMEE=1, AT+CREG=0); for the sockets each family's own TCP/IP Application Note: EG91xN V1.5
(2026-07-21, from the maintainer's Quectel account; not in the repository) and EC200U&EG915U V1.1.
Sockets reach the scenario's services like the W5500's (services/__init__.py GUEST_IP); any host name
resolves to GUEST_IP unless the dns service lists names. Not modelled: baud-rate timing (bytes move at
once), transparent mode, UDP, TCP servers, TLS, SMS, voice, PPP, AT&W persistence across power cycles.
"""
import socket
import threading

from . import GUEST_IP
from .serial import SerialLink

FAMILIES = {
    # objectID and revision for ATI; boot URC. The EG91xN manual documents no power-up URC (none is sent);
    # the EC200U sends RDY (the maintainer's EC200U firmware waits for it).
    "eg91xn": {"model": "EG915N", "revision": "EG915NEAAR03A01M08", "boot": []},
    "ec200u": {"model": "EC200U", "revision": "EC200UEUAAR03A21M08", "boot": ["RDY"]},
}
CME = {3: "operation not allowed", 4: "operation not supported", 10: "SIM not inserted", 11: "SIM PIN required",
       16: "incorrect password", 30: "no network service", 50: "incorrect parameters"}   # manual 12.5
QI_ERR = {   # chapter 4 of each family's TCP/IP note (only the codes the model gives)
    "ec200u": {550: "Unknown error", 552: "Invalid parameters", 555: "Operation not supported",
               558: "Socket write failed", 561: "PDP Context opening failed", 563: "Socket identity has been used",
               565: "DNS parse failed", 566: "Socket connect failed", 567: "Socket has been closed",
               572: "Operation not allowed", 573: "APN not configured"},
    "eg91xn": {550: "Unknown error", 552: "Invalid parameters", 555: "Operation not supported",
               558: "Socket write failed", 561: "Activate PDP context failed", 563: "Socket identity has been used",
               565: "DNS parse failed", 566: "Socket connect failed", 567: "Connection reset",
               572: "Operation not allowed", 573: "APN not configured"},
}
LATENCY_S = 0.2     # simulated network round trip for URCs that follow an OK (QIOPEN, QIDNSGIP)
MAX_SEND = 1460     # TCP/IP note 2.4.10
MAX_READ = 1500     # TCP/IP note 2.4.11


def _args(text: str) -> list:
    """Split AT parameters on commas outside quotes; quotes are removed."""
    out, cur, q = [], "", False
    for ch in text:
        if ch == '"':
            q = not q
        elif ch == "," and not q:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip() or out:
        out.append(cur.strip())
    return out


class Sock:
    def __init__(self, cid: int, mode: int, host: str, port: int):
        self.cid, self.mode, self.host, self.port = cid, mode, host, port
        self.conn = None
        self.state = 1            # QISTATE: 1 opening, 2 connected, 4 closing
        self.rx = bytearray()
        self.total_rx = self.read_rx = self.total_tx = 0
        self.acked = 0            # bytes the peer acknowledged (AT+QISEND=<id>,0)
        self.dead = False         # drop_flows: nothing goes through any more and nothing says so
        self.notified = False     # buffer mode: a recv URC is out and the buffer has not been emptied since


def _mqtt_str(s: str) -> bytes:
    b = s.encode()
    return len(b).to_bytes(2, "big") + b


def _mqtt_packet(first: int, body: bytes) -> bytes:
    n, enc = len(body), bytearray()
    while True:
        d, n = n % 128, n // 128
        enc.append(d | (0x80 if n else 0))
        if not n:
            return bytes([first]) + bytes(enc) + body


class MqttClient:
    """The module's MQTT client towards the scenario's broker: packets out at once, packets in through take()
    so the URCs follow virtual time."""

    def __init__(self, host: str, port: int, conn, lock):
        self.host, self.port, self.conn, self.lock = host, port, conn, lock
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(None)
        self.connecting = self.connected = self.lost = False
        self.closing = False
        self.dead = False         # drop_flows: packets vanish both ways
        self.last_tx = 0.0        # virtual time of the last packet sent (MQTT keep-alive counts from it)
        self.waiting = []         # dead: [kind, msgid, deadline, retries left, tries] for QoS 1 packets
        self.ping_due = None      # dead: when the unanswered PINGREQ times out
        self.inbox = []
        self.store = [None] * 5   # recv/mode 1: up to 5 messages (note 3.3.9)
        threading.Thread(target=self._reader, daemon=True).start()

    def _send(self, data: bytes):
        if self.dead:
            return
        try:
            self.conn.sendall(data)
        except OSError:
            self.lost = True

    def connect(self, cid, version, keepalive, clean, user, password):
        name, level = ("MQIsdp", 3) if version == 3 else ("MQTT", 4)
        flags = (2 if clean else 0) | (0x80 if user else 0) | (0x40 if password else 0)
        body = _mqtt_str(name) + bytes([level, flags]) + keepalive.to_bytes(2, "big") + _mqtt_str(cid)
        body += (_mqtt_str(user) if user else b"") + (_mqtt_str(password) if password else b"")
        self.connecting = True
        self._send(_mqtt_packet(0x10, body))

    def subscribe(self, msgid, pairs):
        self._send(_mqtt_packet(0x82, msgid.to_bytes(2, "big") + b"".join(_mqtt_str(t) + bytes([q]) for t, q in pairs)))

    def unsubscribe(self, msgid, topics):
        self._send(_mqtt_packet(0xA2, msgid.to_bytes(2, "big") + b"".join(_mqtt_str(t) for t in topics)))

    def publish(self, msgid, qos, retain, topic, payload: bytes):
        self._send(_mqtt_packet(0x30 | (qos << 1) | (1 if retain else 0),
                                _mqtt_str(topic) + (msgid.to_bytes(2, "big") if qos else b"") + payload))

    def disconnect(self):
        self._send(b"\xe0\x00")
        self.close()

    def close(self):
        self.closing = True
        try:
            self.conn.close()
        except OSError:
            pass

    def take(self) -> list:
        out, self.inbox = self.inbox, []
        return out

    def _reader(self):
        buf = b""
        try:
            while True:
                chunk = self.conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while len(buf) >= 2:
                    n, mult, i = 0, 1, 1
                    while i < len(buf) and buf[i] & 0x80:
                        n += (buf[i] & 0x7F) * mult
                        mult *= 128
                        i += 1
                    if i >= len(buf):
                        break
                    n += buf[i] * mult
                    if len(buf) < i + 1 + n:
                        break
                    first, body, buf = buf[0], buf[i + 1:i + 1 + n], buf[i + 1 + n:]
                    if self.dead:
                        continue
                    with self.lock:
                        kind = first >> 4
                        self.inbox.append((kind, (first & 0x0F, body) if kind == 3 else body))
        except OSError:
            pass
        with self.lock:
            if not self.closing:
                self.lost = True


class QuectelModem(SerialLink):
    def __init__(self, clock, spec: dict, tcp_targets=None, names=None):
        super().__init__()
        self.clock = clock
        self.uart = spec["uart"]
        self.family = spec.get("family", "eg91xn")
        if self.family not in FAMILIES:
            raise ValueError(f"modem family {self.family!r}: one of {', '.join(FAMILIES)}")
        self.cfg = {"sim": "ready", "pin": "1234", "network": "home", "register_s": 2.0, "csq": 20, "apn": None,
                    **{k: v for k, v in spec.items() if k not in ("uart", "family")}}
        self.tcp_targets = dict(tcp_targets or {})      # (ip, port) -> (host, port) of a scenario service
        self.names = {n.lower().rstrip(".") for n in names} if names else None
        self.events = []          # at_s, kind (cmd / urc / net / note), text
        self.vt = 0.0
        self.line = b""
        self.prompt = None        # (finish(data), length or None for Ctrl-Z, echo) while ">" waits for data
        self.data = bytearray()
        self.pending = []         # (at_s, fn) run by tick
        self.power_up()

    # --- state ---
    def power_up(self):
        self.echo, self.cmee, self.creg_n, self.cereg_n, self.cgreg_n = True, 1, 0, 0, 0
        self.cfun = 1
        self.unlocked = self.cfg["sim"] == "ready"
        self.stat = 0
        self.reg_at = None
        self.apn = ""
        self.pdp_ip = None
        self.qisde = 1            # EG91xN TCP/IP note 2.3.16: default 1 (the EC200U note gives none)
        self.formatcfg = 0        # EG91xN note 2.3.1: the > prompt as 0D0A> (0, default) or 0D0A>0D0A (1)
        self.sockets = {}
        for c in getattr(self, "mqtt", {}).values():
            c.close()
        self.mqtt = {}            # client_idx -> MqttClient (MQTT application note)
        self.mqtt_cfg = {}        # client_idx -> QMTCFG values that outlive a connection
        self.last_err = 0
        self.ipr = 115200
        self._schedule_registration()
        for urc in FAMILIES[self.family]["boot"]:
            self._urc(urc)

    def _schedule_registration(self):
        self._set_stat(2 if self._can_register() else 0)
        self.reg_at = self.vt + float(self.cfg["register_s"]) if self._can_register() else None

    def _can_register(self) -> bool:
        return self.cfun == 1 and self.cfg["sim"] != "absent" and self.unlocked and self.cfg["network"] != "none"

    def _set_stat(self, stat: int):
        if stat == self.stat:
            return
        self.stat = stat
        for name, n in (("CREG", self.creg_n), ("CGREG", self.cgreg_n), ("CEREG", self.cereg_n)):
            if n:
                self._urc(f"+{name}: {stat}")

    def registered(self) -> bool:
        return self.stat in (1, 5)

    def set(self, **kw):
        """Scenario steps and the live page: change the SIM, the network or the signal."""
        with self.lock:
            bad = set(kw) - {"sim", "network", "csq", "register_s", "apn", "drop_flows"}
            if bad:
                raise ValueError(f"modem: unknown field {sorted(bad)[0]!r} (sim, network, csq, register_s, apn, drop_flows)")
            if kw.pop("drop_flows", False):
                n = 0
                for s in self.sockets.values():
                    s.dead, n = True, n + 1
                for c in self.mqtt.values():
                    c.dead, n = True, n + 1
                self.log("net", f"the network dropped {n} open connection(s) without telling the module")
                if not kw:
                    return
            was = self.cfg["network"]
            self.cfg.update(kw)
            self.log("net", ", ".join(f"{k}={v}" for k, v in kw.items()))
            if "network" in kw and kw["network"] != was:
                if kw["network"] in ("none", "denied"):
                    self._drop_network()
                    self._set_stat(0 if kw["network"] == "none" else 3)
                    self.reg_at = None
                else:
                    self._schedule_registration()
            if kw.get("sim") == "absent":
                self._drop_network()
                self._set_stat(0)
                self.reg_at = None

    def _drop_network(self):
        if self.pdp_ip:
            self.pdp_ip = None
            for s in list(self.sockets.values()):
                self._close_sock(s, urc=True)
            for idx, c in list(self.mqtt.items()):
                c.close()
                del self.mqtt[idx]
                self._urc(f"+QMTSTAT: {idx},1")
            self._urc('+QIURC: "pdpdeact",1')

    # --- output ---
    def log(self, kind: str, text: str):
        self.events.append({"at_s": round(self.clock(), 3), "kind": kind, "text": text})

    def _out(self, text: str):
        self.send(f"\r\n{text}\r\n".encode())

    def _urc(self, text: str, data: bytes = b""):
        self.log("urc", text)
        self.send(f"\r\n{text}\r\n".encode() + data)

    def _ok(self):
        self._out("OK")

    def _error(self, cme: int | None = None, qi: int | None = None):
        if qi:
            self.last_err = qi
        if cme is None or self.cmee == 0:
            self._out("ERROR")
        elif self.cmee == 2:
            self._out(f"+CME ERROR: {CME.get(cme, 'unknown')}")
        else:
            self._out(f"+CME ERROR: {cme}")

    # --- input ---
    def on_bytes(self, data: bytes):
        for b in data:
            if self.prompt:
                self._prompt_byte(b)
                continue
            if self.echo:
                self.send(bytes([b]))
            if b in (0x0D, 0x0A):
                line, self.line = self.line, b""
                text = line.decode(errors="replace").strip()
                if text:
                    self._command(text)
            else:
                self.line += bytes([b])

    def _prompt_byte(self, b: int):
        finish, length, echo = self.prompt
        if length is None and b == 0x1B:      # Esc cancels a variable-length send
            self.prompt, self.data = None, bytearray()
            self._ok()
            return
        if length is not None or b != 0x1A:   # Ctrl-Z ends a variable-length send
            self.data.append(b)
            if echo:
                self.send(bytes([b]))
            if length is None or len(self.data) < length:
                return
        data, self.prompt, self.data = bytes(self.data), None, bytearray()
        finish(data)

    def _ask_data(self, finish, length, echo):
        self.prompt = (finish, length, echo)
        self.send(b"\r\n>\r\n" if self.formatcfg == 1 else b"\r\n>")   # both notes show the prompt as ">"

    def _finish_send(self, sock: Sock, data: bytes):
        if sock.state != 2 or not sock.conn:
            self._error(qi=567)
            return
        if not sock.dead:
            try:
                sock.conn.sendall(data)
            except OSError:
                self._error(qi=558)
                return
        sock.total_tx += len(data)
        if not sock.dead:
            sock.acked = sock.total_tx
        self.log("net", f"socket {sock.cid} sent {len(data)} bytes")
        self._out("SEND OK")

    def _command(self, text: str):
        self.log("cmd", text)
        up = text.upper()
        if not up.startswith("AT"):
            self._error()
            return
        body = text[2:]
        if body == "":
            return self._ok()
        if body.upper() in ("E0", "E1"):
            self.echo = body[1] == "1"
            return self._ok()
        if body.upper() in ("I", "I0"):
            f = FAMILIES[self.family]
            return self.send(f"\r\nQuectel\r\n{f['model']}\r\nRevision: {f['revision']}\r\n\r\nOK\r\n".encode())
        if body.upper() in ("&W", "&F", "V1", "Q0"):
            return self._ok()
        if not body.startswith("+"):
            return self._error()
        name, _, rest = body[1:].partition("=") if "=" in body else (body[1:], "", "")
        query = name.endswith("?")
        name = name.rstrip("?").upper()
        fn = getattr(self, "_at_" + name.replace("&", ""), None)
        if fn is None:
            self.log("note", f"not modelled: {text}")
            return self._error()
        if rest == "?":           # test command: the ranges are not modelled, the command exists
            return self._ok()
        fn(_args(rest) if rest else [], query, "=" in body)

    # --- general commands (EG91xN AT Commands Manual V1.5) ---
    def _at_CMEE(self, a, q, w):
        if q:
            return self._out(f"+CMEE: {self.cmee}") or self._ok()
        if a and a[0] in ("0", "1", "2"):
            self.cmee = int(a[0])
            return self._ok()
        self._error(50)

    def _at_GSN(self, a, q, w):
        self._out("866123045678901")
        self._ok()

    _at_CGSN = _at_GSN

    def _at_CIMI(self, a, q, w):
        if not self._sim_ok():
            return
        self._out("286010000000001")
        self._ok()

    def _at_QCCID(self, a, q, w):
        if not self._sim_ok():
            return
        self._out("+QCCID: 89900100000000000017")
        self._ok()

    def _sim_ok(self) -> bool:
        if self.cfg["sim"] == "absent":
            self._error(10)
            return False
        if not self.unlocked:
            self._error(11)
            return False
        return True

    def _at_CPIN(self, a, q, w):
        if q:
            if self.cfg["sim"] == "absent":
                return self._error(10)
            self._out("+CPIN: READY" if self.unlocked else "+CPIN: SIM PIN")
            return self._ok()
        if self.cfg["sim"] == "absent":
            return self._error(10)
        if self.unlocked:
            return self._error(3)
        if a and a[0] == str(self.cfg["pin"]):
            self.unlocked = True
            self._ok()
            self._urc("+CPIN: READY")
            return self._schedule_registration()
        self._error(16)

    def _at_CFUN(self, a, q, w):
        if q:
            return self._out(f"+CFUN: {self.cfun}") or self._ok()
        if a and a[0] in ("0", "1", "4"):
            self.cfun = int(a[0])
            if self.cfun != 1:
                self._drop_network()
                self._set_stat(0)
                self.reg_at = None
            else:
                self._schedule_registration()
            return self._ok()
        self._error(50)

    def _at_CSQ(self, a, q, w):
        rssi = int(self.cfg["csq"]) if self.cfun == 1 and self.cfg["network"] != "none" else 99
        self._out(f"+CSQ: {rssi},99")
        self._ok()

    def _reg(self, name, a, q):
        attr = name.lower() + "_n"
        if q:
            self._out(f"+{name}: {getattr(self, attr)},{self.stat}")
            return self._ok()
        if a and a[0] in ("0", "1", "2"):
            setattr(self, attr, int(a[0]))
            return self._ok()
        self._error(50)

    def _at_CREG(self, a, q, w):
        self._reg("CREG", a, q)

    def _at_CGREG(self, a, q, w):
        self._reg("CGREG", a, q)

    def _at_CEREG(self, a, q, w):
        self._reg("CEREG", a, q)

    def _at_COPS(self, a, q, w):
        if q:
            self._out('+COPS: 0,0,"SIMORA",7' if self.registered() else "+COPS: 0")
            return self._ok()
        self._ok()

    def _at_CGATT(self, a, q, w):
        if q:
            self._out(f"+CGATT: {1 if self.registered() else 0}")
            return self._ok()
        self._ok()

    def _at_IPR(self, a, q, w):
        if q:
            return self._out(f"+IPR: {self.ipr}") or self._ok()
        if a and a[0].isdigit():
            self.ipr = int(a[0])        # bytes move at once: the rate is only recorded
            self.log("note", f"baud rate {self.ipr}")
            return self._ok()
        self._error(50)

    def _at_QURCCFG(self, a, q, w):
        self._ok()

    def _at_QICFG(self, a, q, w):
        if a and a[0].lower() == "formatcfg" and self.family == "eg91xn":
            if len(a) == 1:
                self._out(f'+QICFG: "formatcfg",{self.formatcfg}')
            elif a[1] in ("0", "1"):
                self.formatcfg = int(a[1])
            else:
                return self._error(qi=552)
        self._ok()

    # --- TCP/IP (EC200U&EG915U TCP/IP Application Note V1.1) ---
    def _at_QICSGP(self, a, q, w):
        if len(a) == 1:
            self._out(f'+QICSGP: 1,"{self.apn}","","",0')
            return self._ok()
        if len(a) >= 3 and a[0] == "1":
            self.apn = a[2]
            return self._ok()
        self._error(qi=552)

    def _at_QIACT(self, a, q, w):
        if q:
            if self.pdp_ip:
                self._out(f'+QIACT: 1,1,1,"{self.pdp_ip}"')
            return self._ok()
        if not a or a[0] != "1":
            return self._error(qi=552)
        if not self.registered():
            return self._error(qi=561)
        if self.cfg["apn"] is not None and self.apn != self.cfg["apn"]:
            self.log("net", f"PDP refused: APN {self.apn!r}, the network wants {self.cfg['apn']!r}")
            return self._error(qi=561)
        if not self.pdp_ip:
            self.pdp_ip = "10.64.0.2"
            self.log("net", f"PDP context 1 active, {self.pdp_ip}")
        self._ok()

    def _at_QIDEACT(self, a, q, w):
        for s in list(self.sockets.values()):
            self._close_sock(s, urc=False)
        self.pdp_ip = None
        self._ok()

    def _resolve(self, host: str) -> str | None:
        if host.replace(".", "").isdigit():
            return host
        if self.names is None or host.lower().rstrip(".") in self.names:
            return GUEST_IP
        return None

    def _at_QIOPEN(self, a, q, w):
        if len(a) < 5:
            return self._error(qi=552)
        try:
            ctx, cid, port = int(a[0]), int(a[1]), int(a[4])
            mode = int(a[6]) if len(a) > 6 and a[6] else 0
        except ValueError:
            return self._error(qi=552)
        if a[2] != "TCP" or mode not in (0, 1) or not 0 <= cid <= 11:
            self.log("note", f"not modelled: QIOPEN {a[2]} mode {mode}")
            return self._error(qi=555)
        if cid in self.sockets:
            return self._error(qi=563)
        self._ok()
        s = Sock(cid, mode, a[3], port)
        self.sockets[cid] = s
        err = 0
        if ctx != 1 or not self.pdp_ip:
            err = 561 if not self.pdp_ip else 552
        else:
            ip = self._resolve(a[3])
            target = self.tcp_targets.get((ip, port)) if ip else None
            if ip is None:
                err = 565
            elif target is None:
                err = 566
            else:
                try:
                    s.conn = socket.create_connection(target, timeout=3)
                    s.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    s.conn.settimeout(None)
                    threading.Thread(target=self._reader, args=(s,), daemon=True).start()
                except OSError:
                    err = 566
        if err:
            del self.sockets[cid]
            self.last_err = err
        else:
            s.state = 2
        self.log("net", f"socket {cid} to {a[3]}:{port}: " + ("connected" if not err else f"error {err}"))
        self.pending.append((self.vt + LATENCY_S, lambda: self._urc(f"+QIOPEN: {cid},{err}")))

    def _reader(self, s: Sock):
        conn = s.conn
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                if s.dead:
                    continue
                with self.lock:
                    s.rx += chunk
                    s.total_rx += len(chunk)
        except OSError:
            pass
        with self.lock:
            if self.sockets.get(s.cid) is s and s.state == 2 and not s.dead:
                s.state = 4
                s.closed_by_peer = True

    def _close_sock(self, s: Sock, urc: bool):
        if s.conn:
            try:
                s.conn.close()
            except OSError:
                pass
            s.conn = None
        if urc and s.state == 2:
            self._urc(f'+QIURC: "closed",{s.cid}')
        s.state = 4 if urc else 0
        if not urc:
            self.sockets.pop(s.cid, None)

    def _at_QICLOSE(self, a, q, w):
        try:
            s = self.sockets.get(int(a[0]))
        except (ValueError, IndexError):
            return self._error(qi=552)
        if s:
            self._close_sock(s, urc=False)
        self._ok()

    def _at_QISTATE(self, a, q, w):
        for s in sorted(self.sockets.values(), key=lambda s: s.cid):
            if len(a) == 2 and a[0] == "1" and str(s.cid) != a[1]:
                continue
            self._out(f'+QISTATE: {s.cid},"TCP","{s.host}",{s.port},0,{s.state},1,0,{s.mode},"uart1"')
        self._ok()

    def _at_QISEND(self, a, q, w):
        try:
            s = self.sockets.get(int(a[0]))
            length = int(a[1]) if len(a) > 1 else None
        except (ValueError, IndexError):
            return self._error(qi=552)
        if length == 0:
            if not s:
                return self._error(qi=552)
            self._out(f"+QISEND: {s.total_tx},{s.acked},{s.total_tx - s.acked}")
            return self._ok()
        if not s or s.state != 2 or (length is not None and not 0 < length <= MAX_SEND):
            return self._error(qi=567 if s else 552)
        self._ask_data(lambda data: self._finish_send(s, data), length, bool(self.qisde))

    def _at_QIRD(self, a, q, w):
        try:
            s = self.sockets.get(int(a[0]))
            length = int(a[1]) if len(a) > 1 else MAX_READ
        except (ValueError, IndexError):
            return self._error(qi=552)
        if not s:
            return self._error(qi=552)
        if length == 0:
            self._out(f"+QIRD: {s.total_rx},{s.read_rx},{len(s.rx)}")
            return self._ok()
        n = min(length, MAX_READ, len(s.rx))
        data, s.rx = bytes(s.rx[:n]), s.rx[n:]
        s.read_rx += n
        if not s.rx:
            s.notified = False
        self.send(f"\r\n+QIRD: {n}\r\n".encode() + data + (b"\r\n" if n else b"") + b"\r\nOK\r\n")

    def _at_QISDE(self, a, q, w):
        if q:
            return self._out(f"+QISDE: {self.qisde}") or self._ok()
        if a and a[0] in ("0", "1"):
            self.qisde = int(a[0])
            return self._ok()
        self._error(qi=552)

    def _at_QIDNSGIP(self, a, q, w):
        if len(a) < 2:
            return self._error(qi=552)
        if not self.pdp_ip:
            return self._error(qi=561)
        self._ok()
        ip = self._resolve(a[1])
        if ip:
            urcs = ['+QIURC: "dnsgip",0,1,600', f'+QIURC: "dnsgip","{ip}"']
        else:
            urcs = ['+QIURC: "dnsgip",565,0,0']
        self.pending.append((self.vt + LATENCY_S, lambda: [self._urc(u) for u in urcs]))

    def _at_QIGETERROR(self, a, q, w):
        self._out(f"+QIGETERROR: {self.last_err},{QI_ERR[self.family].get(self.last_err, 'Unknown error')}")
        self._ok()

    # --- MQTT (EG91xN MQTT Application Note V1.4, EC200U&EG915U MQTT Application Note V1.1) ---
    def _cfg(self, idx: int) -> dict:
        return self.mqtt_cfg.setdefault(idx, {"version": 3, "keepalive": 120, "session": 1, "recv/mode": [0, 0],
                                              "timeout": [5, 3, 0]})   # note 3.3.1 defaults

    def _idx(self, a, i=0):
        try:
            idx = int(a[i])
        except (ValueError, IndexError):
            return None
        return idx if 0 <= idx <= 5 else None

    def _at_QMTCFG(self, a, q, w):
        key = a[0].lower() if a else ""
        idx = self._idx(a, 1)
        if key not in ("version", "keepalive", "session", "recv/mode", "timeout"):
            return self._ok()     # other options (ssl, will, aliauth, timeout, ...) are accepted, not modelled
        if idx is None:
            return self._error()
        cfg = self._cfg(idx)
        vals = a[2:]
        if not vals:
            v = cfg[key]
            self._out(f'+QMTCFG: "{key}",' + (",".join(map(str, v)) if isinstance(v, list) else str(v)))
            return self._ok()
        if idx in self.mqtt and key in ("version", "session", "recv/mode"):
            return self._error()  # "if the MQTT connection is not established"
        try:
            nums = [int(x) for x in vals]
        except ValueError:
            return self._error()
        if key == "version" and nums[0] in (3, 4):
            cfg["version"] = nums[0]
        elif key == "keepalive" and 0 <= nums[0] <= 3600:
            cfg["keepalive"] = nums[0]
        elif key == "session" and nums[0] in (0, 1):
            cfg["session"] = nums[0]
        elif key == "timeout" and 1 <= nums[0] <= 60 and len(nums) == 3 and 0 <= nums[1] <= 10 and nums[2] in (0, 1):
            cfg["timeout"] = nums
        elif key == "recv/mode" and nums[0] in (0, 1):
            cfg["recv/mode"] = [nums[0], nums[1] if len(nums) > 1 else cfg["recv/mode"][1]]
        else:
            return self._error()
        self._ok()

    def _at_QMTOPEN(self, a, q, w):
        if q:
            for idx, c in sorted(self.mqtt.items()):
                self._out(f'+QMTOPEN: {idx},"{c.host}",{c.port}')
            return self._ok()
        idx = self._idx(a)
        try:
            port = int(a[2])
        except (ValueError, IndexError):
            return self._error()
        if idx is None:
            return self._error()
        self._ok()
        result = 0
        if idx in self.mqtt:
            result = 2
        elif not self.pdp_ip:
            result = 3
        else:
            ip = self._resolve(a[1])
            target = self.tcp_targets.get((ip, port)) if ip else None
            if ip is None:
                result = 4
            elif target is None:
                result = 5
            else:
                try:
                    self.mqtt[idx] = MqttClient(a[1], port, socket.create_connection(target, timeout=3), self.lock)
                except OSError:
                    result = 5
        self.log("net", f"MQTT {idx} to {a[1]}:{port}: " + ("open" if result == 0 else f"result {result}"))
        self.pending.append((self.vt + LATENCY_S, lambda: self._urc(f"+QMTOPEN: {idx},{result}")))

    def _at_QMTCLOSE(self, a, q, w):
        idx = self._idx(a)
        if idx is None or idx not in self.mqtt:
            return self._error()
        self.mqtt.pop(idx).close()
        self._ok()
        self.pending.append((self.vt + LATENCY_S, lambda: self._urc(f"+QMTCLOSE: {idx},0")))

    def _at_QMTCONN(self, a, q, w):
        if q:
            for idx, c in sorted(self.mqtt.items()):
                self._out(f"+QMTCONN: {idx},{3 if c.connected else 2 if c.connecting else 1}")
            return self._ok()
        idx = self._idx(a)
        c = self.mqtt.get(idx)
        if c is None or len(a) < 2:
            return self._error()
        cfg = self._cfg(idx)
        c.connect(a[1], cfg["version"], cfg["keepalive"], cfg["session"],
                  a[2] if len(a) > 2 else None, a[3] if len(a) > 3 else None)
        self.log("net", f"MQTT {idx} CONNECT {a[1]} (v3.{1 if cfg['version'] == 4 else 0}{'.1' if cfg['version'] == 4 else ''})")
        self._ok()

    def _at_QMTDISC(self, a, q, w):
        idx = self._idx(a)
        c = self.mqtt.get(idx)
        if c is None:
            return self._error()
        c.disconnect()
        del self.mqtt[idx]
        self._ok()
        self.pending.append((self.vt + LATENCY_S, lambda: self._urc(f"+QMTDISC: {idx},0")))

    def _at_QMTSUB(self, a, q, w):
        idx = self._idx(a)
        c = self.mqtt.get(idx)
        try:
            msgid = int(a[1])
            pairs = [(a[i], int(a[i + 1])) for i in range(2, len(a) - 1, 2)]
        except (ValueError, IndexError):
            return self._error()
        if c is None or not c.connected or not pairs or not 1 <= msgid <= 65535:
            return self._error()
        c.subscribe(msgid, pairs)
        self._sent(idx, c, "QMTSUB", msgid)
        self._ok()

    def _at_QMTUNS(self, a, q, w):
        idx = self._idx(a)
        c = self.mqtt.get(idx)
        try:
            msgid = int(a[1])
        except (ValueError, IndexError):
            return self._error()
        if c is None or not c.connected or len(a) < 3:
            return self._error()
        c.unsubscribe(msgid, a[2:])
        self._sent(idx, c, "QMTUNS", msgid)
        self._ok()

    def _at_QMTPUBEX(self, a, q, w):
        idx = self._idx(a)
        c = self.mqtt.get(idx)
        try:
            msgid, qos, retain, topic, length = int(a[1]), int(a[2]), int(a[3]), a[4], int(a[5])
        except (ValueError, IndexError):
            return self._error()
        if c is None or not c.connected or qos not in (0, 1, 2) or not 0 < length <= MAX_READ or (qos == 0) != (msgid == 0):
            return self._error()
        if qos == 2:              # the scenario broker has no QoS 2 flow
            self.log("note", "not modelled: QMTPUBEX with QoS 2")
            return self._error()

        def finish(data):
            c.publish(msgid, qos, retain, topic, data)
            self._sent(idx, c, "QMTPUBEX" if qos else None, msgid)
            self.log("net", f"MQTT {idx} PUBLISH {topic} ({len(data)} bytes, QoS {qos})")
            self._ok()
            if qos == 0:          # no ACK for QoS 0 (note 3.3.8)
                self.pending.append((self.vt + LATENCY_S, lambda: self._urc(f"+QMTPUBEX: {idx},{msgid},0")))
        self._ask_data(finish, length, False)

    def _sent(self, idx, c, ack_kind, msgid):
        """A packet left: the keep-alive restarts; on a dead connection a packet that needs an ACK starts its
        timeout (pkt_timeout, retry_times: note 3.3.1)."""
        c.last_tx = self.vt
        if c.dead and ack_kind:
            pkt, retries, _ = self._cfg(idx)["timeout"]
            c.waiting.append([ack_kind, msgid, self.vt + pkt, retries, 0])

    def _dead_client(self, idx, c) -> bool:
        """Timeouts on a connection the network dropped; True when the module gives the connection up."""
        pkt, _, notice = self._cfg(idx)["timeout"]
        for w in list(c.waiting):
            kind, msgid, deadline, left, tries = w
            if self.vt < deadline:
                continue
            if left > 0:            # resend (nothing arrives anyway)
                w[2], w[3], w[4] = deadline + pkt, left - 1, tries + 1
                if notice:
                    self._urc(f"+{kind}: {idx},{msgid},1,{tries + 1}")
            else:
                c.waiting.remove(w)
                self._urc(f"+{kind}: {idx},{msgid},2")
        keepalive = self._cfg(idx)["keepalive"]
        if keepalive and c.ping_due is None and self.vt - c.last_tx >= keepalive:
            c.ping_due, c.last_tx = self.vt + pkt, self.vt     # PINGREQ sent, no PINGRESP will come
            self.log("net", f"MQTT {idx} PINGREQ (no answer: the connection was dropped)")
        if c.ping_due is not None and self.vt >= c.ping_due:
            self._urc(f"+QMTSTAT: {idx},2")                   # PINGREQ timed out (note table 4)
            return True
        return False

    def _recv_line(self, idx, msgid, topic, payload: bytes) -> str:
        text = payload.decode(errors="replace")
        n = f",{len(payload)}" if self._cfg(idx)["recv/mode"][1] else ""
        return f'+QMTRECV: {idx},{msgid},"{topic}"{n},"{text}"'

    def _at_QMTRECV(self, a, q, w):
        if q:
            for idx, c in sorted(self.mqtt.items()):
                self._out(f"+QMTRECV: {idx}," + ",".join("1" if m else "0" for m in c.store))
            return self._ok()
        idx = self._idx(a)
        c = self.mqtt.get(idx)
        if c is None:
            return self._error()
        ids = [int(a[1])] if len(a) > 1 and a[1].isdigit() else range(5)
        for i in ids:
            if 0 <= i < 5 and c.store[i]:
                msgid, topic, payload = c.store[i]
                c.store[i] = None
                self._out(self._recv_line(idx, msgid, topic, payload))
        self._ok()

    def _mqtt_packet(self, idx, c, pkt):
        kind, body = pkt
        if kind == 2:             # CONNACK
            c.connecting, c.connected = False, body[1] == 0
            self._urc(f"+QMTCONN: {idx},0,{body[1]}")
        elif kind == 9:           # SUBACK
            msgid = int.from_bytes(body[:2], "big")
            self._urc(f"+QMTSUB: {idx},{msgid},0," + ",".join(str(g) for g in body[2:]))
        elif kind == 11:          # UNSUBACK
            self._urc(f"+QMTUNS: {idx},{int.from_bytes(body[:2], 'big')},0")
        elif kind == 4:           # PUBACK
            self._urc(f"+QMTPUBEX: {idx},{int.from_bytes(body[:2], 'big')},0")
        elif kind == 3:           # PUBLISH from the server
            flags, data = body
            tl = int.from_bytes(data[:2], "big")
            topic = data[2:2 + tl].decode(errors="replace")
            i = 2 + tl
            msgid = int.from_bytes(data[i:i + 2], "big") if flags & 6 else 0
            payload = data[i + (2 if flags & 6 else 0):]
            self.log("net", f"MQTT {idx} message on {topic} ({len(payload)} bytes)")
            if self._cfg(idx)["recv/mode"][0] == 0:
                self._urc(self._recv_line(idx, msgid, topic, payload))
            else:
                free = next((k for k in range(5) if c.store[k] is None), None)
                if free is None:
                    self.log("note", f"MQTT {idx}: buffer full (5 messages), message dropped")
                    return
                c.store[free] = (msgid, topic, payload)
                n = f",{len(payload)}" if self._cfg(idx)["recv/mode"][1] else ""
                self._urc(f"+QMTRECV: {idx},{free}{n}")

    # --- time ---
    def tick(self, vt: float):
        """The runner's slice: registration, deferred URCs and incoming socket data."""
        with self.lock:
            self.vt = vt
            if self.prompt:         # nothing is reported while the firmware types data after ">"
                return
            if self.reg_at is not None and vt >= self.reg_at:
                self.reg_at = None
                if self._can_register():
                    self._set_stat(5 if self.cfg["network"] == "roaming" else 3 if self.cfg["network"] == "denied" else 1)
                    self.log("net", f"registration {self.stat}")
            due = [p for p in self.pending if p[0] <= vt]
            self.pending = [p for p in self.pending if p[0] > vt]
            for _, fn in due:
                fn()
            for s in list(self.sockets.values()):
                if s.mode == 1:
                    while s.rx:
                        chunk, s.rx = bytes(s.rx[:MAX_READ]), s.rx[MAX_READ:]
                        s.read_rx += len(chunk)
                        self._urc(f'+QIURC: "recv",{s.cid},{len(chunk)}', chunk)
                elif s.rx and not s.notified:
                    s.notified = True
                    self._urc(f'+QIURC: "recv",{s.cid}')
                if getattr(s, "closed_by_peer", False) and not s.rx:
                    s.closed_by_peer = False
                    self._urc(f'+QIURC: "closed",{s.cid}')
            for idx, c in list(self.mqtt.items()):
                if c.dead and self._dead_client(idx, c):
                    c.close()
                    del self.mqtt[idx]
                    continue
                for pkt in c.take():
                    self._mqtt_packet(idx, c, pkt)
                if c.lost:
                    c.close()
                    del self.mqtt[idx]
                    self._urc(f"+QMTSTAT: {idx},1")   # connection closed or reset by the peer (note table 4)
