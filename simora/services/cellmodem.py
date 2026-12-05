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
        self.notified = False     # buffer mode: a recv URC is out and the buffer has not been emptied since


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
        self.prompt = None        # (sock, length or None for Ctrl-Z) while AT+QISEND waits for data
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
            bad = set(kw) - {"sim", "network", "csq", "register_s", "apn"}
            if bad:
                raise ValueError(f"modem: unknown field {sorted(bad)[0]!r} (sim, network, csq, register_s, apn)")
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
        sock, length = self.prompt
        if length is None and b == 0x1B:      # Esc cancels a variable-length send
            self.prompt, self.data = None, bytearray()
            self._ok()
            return
        if length is None and b == 0x1A:      # Ctrl-Z sends it
            self._finish_send(sock)
            return
        self.data.append(b)
        if self.qisde:
            self.send(bytes([b]))
        if length is not None and len(self.data) >= length:
            self._finish_send(sock)

    def _finish_send(self, sock: Sock):
        data, self.prompt, self.data = bytes(self.data), None, bytearray()
        if sock.state != 2 or not sock.conn:
            self._error(qi=567)
            return
        try:
            sock.conn.sendall(data)
        except OSError:
            self._error(qi=558)
            return
        sock.total_tx += len(data)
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
                with self.lock:
                    s.rx += chunk
                    s.total_rx += len(chunk)
        except OSError:
            pass
        with self.lock:
            if self.sockets.get(s.cid) is s and s.state == 2:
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
            self._out(f"+QISEND: {s.total_tx},{s.total_tx},0")
            return self._ok()
        if not s or s.state != 2 or (length is not None and not 0 < length <= MAX_SEND):
            return self._error(qi=567 if s else 552)
        self.prompt = (s, length)
        self.send(b"\r\n>\r\n" if self.formatcfg == 1 else b"\r\n>")   # both notes show the prompt as ">"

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
