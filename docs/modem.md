# Cellular modem model: Quectel EG91xN / EC200U (S3-11)

`simora/services/cellmodem.py` plays a Quectel LTE Cat 1 module on one of the device's UARTs. The firmware
talks AT to it as to the real module; the module's own TCP/IP stack reaches the scenario's services (HTTP,
MQTT) the way the W5500 model does (`services/__init__.py` `GUEST_IP`).

```yaml
services:
  http: {routes: {"GET /ping": {status: 200, body: "pong"}}}
  modem: {uart: 2, family: eg91xn, apn: internet, register_s: 2}
steps:
  - expect: {modem: {sent: '^AT\+QIACT=1'}, within: 5s}
  - modem: {network: none}          # coverage lost: pdpdeact, sockets closed, registration lost
  - modem: {network: home}          # back after register_s
```

## Families

Quectel ships the two modules the maintainer uses in two firmware families with separate manuals:

| | EG91xN (EG915N, EC200N/A) | EC200U (EC200U, EG915U) |
|---|---|---|
| Chipset | ASR | Unisoc |
| AT manual | ECx00x&EG800AK&EG800K&EG810M&EG91xN&EG915K&EG950A Series AT Commands Manual V1.5 (2026-06-30) | EC200U&EG91xU&EG915G Series AT Commands Manual V1.1 |
| TCP/IP | ECx00x&EG800AK&EG800K&EG810M&EG91xN&EG915K&EG950A Series TCP/IP Application Note V1.5 (2026-07-21; from the maintainer's Quectel account, confidential: not in the repository) | EC200U&EG915U Series TCP/IP Application Note V1.1 (2021-08-17) |
| MQTT | EC200x&EG800K&EG810M&EG91xN&EG912Y&EG950A Series MQTT Application Note V1.4 | EC200U&EG915U Series MQTT Application Note V1.1 (2021-08-20) |
| SSL | (not read: the EG91xN SSL note needs a Quectel account) | EC200U&EG915U Series SSL Application Note V1.1 (2021-08-17) |
| Power-up URC | none documented | `RDY` (the maintainer's EC200U firmware waits for it) |

`family:` sets `ATI`, the power-up URC, the result texts of `AT+QIGETERROR` and `AT+QICFG="formatcfg"`. Each
family's socket commands follow its own TCP/IP note. The two notes agree on the commands and frames the
model and the driver use (QICSGP, QIACT, QIOPEN with `+QIOPEN` after `OK`, QISEND, QIRD, QICLOSE, QIDNSGIP,
the URCs). They differ in: the EG91xN accepts context IDs 1-15 (at most three active) where the EC200U
accepts 1-7; a full send buffer is `SEND ERROR` on the EG91xN and `SEND FAIL` on the EC200U; some result texts
(561, 567); the EG91xN has `AT+QICFG="formatcfg"` for the `>` prompt (default `<CR><LF>>`, or with a
trailing `<CR><LF>`), `"TCP/SendMode"` (default: `SEND OK` at once) and `"recv/buffersize"` (default 15360
bytes). The maintainer's EC200U firmware (PMS 1.0.3, written against the same
note and run on hardware) parses the same frames: `+QIRD: <n>` then the bytes then `OK`, the `>` prompt,
`+QIURC: "recv",<id>[,<len>]`.

## Modelled (command: source section)

General (AT manual): `AT`, `ATE0/1` (2.16; factory default ATE1, table 12.2), `ATI` (2.1), `AT&W`, `AT+CMEE`
(2.22; default 1, CME codes 12.5), `AT+GSN`/`CGSN`, `AT+CIMI`, `AT+QCCID`, `AT+CPIN?/=` (5.3; `+CPIN: READY`
URC after the PIN), `AT+CFUN` (2.21), `AT+CSQ` (6.3; 99 without network), `AT+CREG`/`CGREG`/`CEREG` with URCs
(6.2, 10.11, 10.14; stat 0/1/2/3/5), `AT+COPS?` (6.1), `AT+CGATT?`, `AT+IPR` (recorded only), test commands
`=?` answer `OK`.

TCP/IP (TCP/IP note 2.4): `AT+QICSGP`, `AT+QIACT`/`QIACT?`/`QIDEACT`, `AT+QIOPEN` "TCP" in buffer (0) and
direct push (1) modes with `+QIOPEN: <id>,<err>` after `OK`, `AT+QICLOSE`, `AT+QISTATE`, `AT+QISEND`
(fixed length, variable length to Ctrl-Z, Esc cancels, `=<id>,0` query; data echo per `AT+QISDE`),
`AT+QIRD` (`=<id>,0` query), `AT+QIDNSGIP` with its URCs, `AT+QIGETERROR` (error codes chapter 4), `AT+QICFG`
and `AT+QURCCFG` accepted. URCs (2.5): `"recv"` (buffer: once until the buffer is read empty; direct push:
with the data, at most 1500 bytes each), `"closed"`, `"pdpdeact"`.

MQTT (both MQTT notes; the commands, URCs and defaults the model uses are the same in both): `AT+QMTCFG`
`"version"` (default 3 = MQTT 3.1, CONNECT as "MQIsdp" level 3; 4 = 3.1.1), `"keepalive"` (120 s),
`"session"` (clean, 1), `"recv/mode"` (default 0: the message inside the URC, no length), other options
accepted; `AT+QMTOPEN` with `+QMTOPEN: <idx>,<result>` (0, 2 occupied, 3 no PDP, 4 DNS, 5 connect error),
`AT+QMTCONN` with `+QMTCONN: <idx>,0,<ret_code>` after the broker's CONNACK, `AT+QMTSUB`/`QMTUNS` with the
granted QoS, `AT+QMTPUBEX` (`>`, the data, `OK`, then `+QMTPUBEX: <idx>,<msgid>,0` at once for QoS 0 or
after the PUBACK for QoS 1), `+QMTRECV` in the URC or stored (recv/mode 1, five slots, `AT+QMTRECV`),
`AT+QMTDISC`, `AT+QMTCLOSE`, `+QMTSTAT: <idx>,1` when the broker closes or the network is lost. The
connection goes to the scenario's `mqtt` broker (`services/mqtt.py`, which reads the protocol name and level
of CONNECT and answers UNSUBSCRIBE).

TLS (EC200U&EG915U SSL note; the EG91xN is assumed to answer the same until its own note is read):
`AT+QSSLCFG` per SSL context 0..5 (defaults `sslversion` 4 all, `ciphersuite` 0XFFFF, `seclevel` 0 no
authentication, `ignorelocaltime` 1; `cacert`, `clientcert`, `clientkey` are module file paths), `AT+QSSLOPEN` with
`+QSSLOPEN: <id>,<err>` after `OK` (579 = SSL handshake fail), `AT+QSSLSEND`, `AT+QSSLRECV` (framed like QIRD),
`AT+QSSLCLOSE`, `AT+QSSLSTATE`, `+QSSLURC: "recv"` and `"closed"`; the socket ids are shared with QIOPEN.
`AT+QMTCFG="ssl",<idx>,1,<ctx>` puts MQTT on TLS; a failed handshake there is `+QMTOPEN: <idx>,5`, as EC200U
users report it on the Quectel forum. The module ends TLS and the scenario's services stay plain: TLS to 443
reaches the HTTP stub and TLS to 8883 the broker; plain TCP to those ports finds nothing (566) and TLS to 80 or
1883 fails the handshake (579). Scenario inputs: `files` (what is in the module's file system; AT+QFUPL is not
modelled) and `tls: {ca, client_auth}` (the file whose CA verifies the servers, and whether they ask for a client
certificate). The handshake fails when the servers take TLS 1.2 and `sslversion` is 0-2, when `seclevel` is 1 or 2
and `cacert` is unset, missing or another CA, or when `client_auth` is on and `seclevel` is below 2 or a client
file is missing. Not modelled: certificate contents, expiry and the clock (`ignorelocaltime`), SNI, cipher
suites, DTLS, transparent mode. The workbench modem has `UFS:ca.pem` and servers verified by it.

Dropped connections (`drop_flows: true`, the page's "Drop connections", `modem_set drop_flows`): the carrier's
NAT or firewall forgets the open connections, a known field failure. The module is not told: every open socket
and MQTT connection stays "connected" (`AT+QISTATE`, `AT+QMTCONN?`) but carries nothing either way; new
connections work. What the module does then follows the notes: `AT+QISEND=<id>,0` shows the bytes that are
never acknowledged; a QoS 1 publish, subscribe or unsubscribe fails with `<result>` 2 after `pkt_timeout` x (1 +
`retry_times`) (`AT+QMTCFG="timeout"`, default 5 s and 3, resend notices only with `timeout_notice` 1); with no
packet sent for `keep_alive_time` the module sends PINGREQ and, unanswered, reports `+QMTSTAT: <idx>,2`. A QoS 0
publish every few seconds keeps the keep-alive from ever firing, so such a device never notices.
Assumption: the PINGREQ is given up after one `pkt_timeout` (the notes give no figure).

Network side (scenario inputs, not from a manual): registration after `register_s` virtual seconds, the
network `home`/`roaming`/`denied`/`none`, a SIM `ready`/`absent`/`pin`, `csq`, an APN the network accepts
(wrong APN: `QIACT` fails, error 561). URCs that follow an `OK` come 0.2 virtual seconds later. Any host
name resolves to the services' address unless the `dns` service lists names (then other names fail, 565).

## Checked end to end

`spikes/cellular` (`sh spikes/cellular/check.sh`): verino-drivers `quectel` on the ESP32 (QEMU) and the
BlackPill (Renode) registers, activates the PDP context, fetches `GET /ping` from the scenario's HTTP service
through the model's sockets, notices `pdpdeact` when the scenario drops the network, deactivates, registers
again and fetches again. The twins (no reconnect) fail where they should. The MQTT pair publishes a counter
every second, takes commands from `cmd/led` and, after the network is dropped and comes back, opens, connects
and subscribes again; its twin forgets to subscribe again and misses the second command. The TLS pair (BlackPill) fetches over
HTTPS with server authentication; its twin trusts the old CA file and fails the handshake (579).

## In the workbench

An app with a `Quectel` object gets the modem like the Modbus meter: `pins::UART_MODEM` is the UART that
Verino's buses example gives the GPS on that board (ESP32 UART2 GPIO17/16, BlackPill USART2 PA2/PA3), the
session gets `services.modem` (EG91xN, SIM ready, registered after 2 s, APN `internet`) with the MQTT broker and
the HTTP stub, and the build base links verino-drivers `quectel`. The page's LTE box and the assistant's
`modem_set` tool change the network (home, roaming, denied, none), the SIM and the signal; the network log shows
the modem's URCs and what it did (the AT lines stay in the run's report). Eval tasks `lte-telemetry` and `lte-silent` (dropped connections; the field report names the symptom, not
the cause; its twin publishes with QoS 0 and never notices). `lte-telemetry`
(BlackPill, MQTT telemetry and a LED from MQTT, coverage lost and back; its twin does not subscribe again after
the reconnect and fails the last check), checks `modem_set` and `modem_used`.

## Assumptions and gaps

- `AT+QISDE` default 1: from the EG91xN note (2.3.16); the EC200U note gives none, the same is assumed.
- The `>` prompt: `<CR><LF>>` without a space for both families (the EC200U note shows only `>`).
- Esc after `AT+QISEND=<id>` answers `OK`: both notes say Esc cancels but not what comes back.
- `AT+QICFG="passiveclosed"` (EG91xN, default 0) is not modelled: a peer close always gives `+QIURC: "closed"`.
- The notes' flow chart (power on, `AT+CPIN?` within 20 s, PS registration within 60 s, QIACT 150 s, QIOPEN
  150 s, QICLOSE 10 s, QIDEACT 40 s, deactivate and activate again after five failed opens) sets the driver's
  default timeouts; the model answers at once and does not check the host keeps to it.
- Not modelled: `AT+IPR` (it changes nothing; `baud:` in the scenario gives the modem a fixed rate), transparent mode (2), UDP,
  TCP servers, TLS (`QSSL*`), HTTP(S) and FTP commands, SMS, voice, PSM, PPP, CMUX, the RI pin. An unmodelled
  command answers `ERROR` and is listed in the run's events as `not modelled`.
- MQTT: QoS 2 (`ERROR`, listed as not modelled), TLS, will messages, keep-alive pings and `+QMTPING`
  (the broker does not time clients out), the cloud logins (`aliauth` and the like). The `+QMTSTAT` code for a
  lost network is 1 (closed or reset by the peer); the notes do not say which code a module gives then.
