# `simora stress`: how a firmware takes what goes wrong

```
python3 -m simora stress sim/scenario.yaml [--window 4] [--json]
```

The scenario is an ordinary one that passes: it brings the app to its normal work. In the same run Simora then watches the app,
and one after the other unplugs every I2C and SPI part and plugs it in again, inverts one bit in each of its answers, leaves it out at power-up and plugs it in later, lets one part of each I2C bus
hold SDA low until the app clocks it out (boards that Renode runs), and cuts the power at three moments. No expectations have to be written: the app is compared with itself, numbers left out ("TEMP 23.5 C" counts as
"TEMP # C"). Its MQTT messages and an answer of its web server count like printed lines.

| Finding | Meaning | Exit code |
| --- | --- | --- |
| crash | a panic, a fault handler or a watchdog spoke, or the app started again by itself | 1 |
| hang | nothing is printed any more, or (an app that prints nothing) no part is talked to; also when one missing part stops all the rest | 1 |
| lost | the part is back and lines from before are not, or the app never talks to it again | 1 |
| silent | the part is gone and nobody is told: the app prints on in the same shapes (a stale value), or nothing at all until it is back | 0, a warning |

`stress.json` in the output folder (`.simora/<scenario>-stress`) has every trial and finding with its time. After a crash, a hang or a lost part
the board is switched off and on, so one finding does not hide the next.

- `--window`: how long the app is watched each time, in virtual seconds. Take more than two rounds of its slowest line.
- An app that means to stop (`vr::log::fatal` when a sensor goes missing) is reported as a crash or a hang. Whether that is right is yours to say.
  At power-up only the end counts: the app may wait or restart until the part is there.
- In the workbench: "Try failures" above the board. For agents: the tool `try_failures`; in an evaluation task the check `stress: pass`.
- Limits: parts on plain pins and network services stay as they are; what docs/limits.md says about `fault` and `power` holds here.
- Checked against five kinds of app on QEMU, esp-emulator and Renode: `python3 checks/stress_kinds.py`.
