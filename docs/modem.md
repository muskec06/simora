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
| MQTT | EC200x&EG800K&EG810M&EG91xN&EG912Y&EG950A Series MQTT Application Note V1.4 | (not read yet) |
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

Network side (scenario inputs, not from a manual): registration after `register_s` virtual seconds, the
network `home`/`roaming`/`denied`/`none`, a SIM `ready`/`absent`/`pin`, `csq`, an APN the network accepts
(wrong APN: `QIACT` fails, error 561). URCs that follow an `OK` come 0.2 virtual seconds later. Any host
name resolves to the services' address unless the `dns` service lists names (then other names fail, 565).

## Checked end to end

`spikes/cellular` (`sh spikes/cellular/check.sh`): verino-drivers `quectel` on the ESP32 (QEMU) and the
BlackPill (Renode) registers, activates the PDP context, fetches `GET /ping` from the scenario's HTTP service
through the model's sockets, notices `pdpdeact` when the scenario drops the network, deactivates, registers
again and fetches again. The twins (no reconnect) fail where they should.

## Assumptions and gaps

- `AT+QISDE` default 1: from the EG91xN note (2.3.16); the EC200U note gives none, the same is assumed.
- The `>` prompt: `<CR><LF>>` without a space for both families (the EC200U note shows only `>`).
- Esc after `AT+QISEND=<id>` answers `OK`: both notes say Esc cancels but not what comes back.
- `AT+QICFG="passiveclosed"` (EG91xN, default 0) is not modelled: a peer close always gives `+QIURC: "closed"`.
- The notes' flow chart (power on, `AT+CPIN?` within 20 s, PS registration within 60 s, QIACT 150 s, QIOPEN
  150 s, QICLOSE 10 s, QIDEACT 40 s, deactivate and activate again after five failed opens) sets the driver's
  default timeouts; the model answers at once and does not check the host keeps to it.
- Not modelled: baud-rate timing (bytes move at once; `AT+IPR` changes nothing), transparent mode (2), UDP,
  TCP servers, TLS (`QSSL*`), HTTP(S) and FTP commands, SMS, voice, PSM, PPP, CMUX, the RI pin. An unmodelled
  command answers `ERROR` and is listed in the run's events as `not modelled`.
- MQTT commands: S3-11b.
