# `simora stress`: how a firmware takes what goes wrong

```
python3 -m simora stress sim/scenario.yaml [--window 4] [--json]
```

The scenario is an ordinary one that passes: it brings the app to its normal work. In the same run Simora then watches the app,
and one after the other unplugs every I2C and SPI part and plugs it in again, inverts one bit in each of its answers, leaves it out at power-up and plugs it in later, lets one part of each I2C bus
hold SDA low until the app clocks it out (boards that Renode runs) and SCL low for two windows (all boards but the C5 and C6), lets the supply sag for 20 ms to a level that warns and for 1 s to one that stops or restarts the chip
(STM32, M031/M032, nRF52840, ESP32, S3 and C3: an app that waits for the end of the power after the warning never comes back), and cuts the power at three moments. An app that erases flash at its start or in its normal work also gets power cuts at the end of an erase. No expectations have to be written: the app is compared with itself, numbers left out ("TEMP 23.5 C" counts as
"TEMP # C"). Its MQTT messages and an answer of its web server count like printed lines.

| Finding | Meaning | Exit code |
| --- | --- | --- |
| crash | a panic, a fault handler or a watchdog spoke, or the app started again by itself | 1 |
| hang | nothing is printed any more, or (an app that prints nothing) no part is talked to; also when one missing part stops all the rest | 1 |
| lost | the part is back and lines from before are not, or the app never talks to it again; after a power cut: a number that every ordinary cut kept is back at its value of the very first start | 1 |
| wear | the app erases a flash sector in its normal work so often that the data sheet's cycles are used up within a year | 1 |
| overflow | a task's stack, or `main`'s, ran over its end; what an app does about an error often goes deepest (QEMU and Renode, docs/limits.md) | 1 |
| stack | a stack had less than 256 bytes left: an interrupt at that moment can need more than 200 | 0, a warning |
| silent | the part is gone and nobody is told: the app prints on in the same shapes (a stale value), or nothing at all until it is back | 0, a warning |

`stress.json` in the output folder (`.simora/<scenario>-stress`) has every trial and finding with its time. After a crash, a hang or a lost part
the board is switched off and on, so one finding does not hide the next.
The first power cut (and the first at an erase of each kind) is watched in full. The later ones end when all of the normal work is back in the second half of a window;
when it is not, they are watched in full too. An app that works well after such a cut and falls over seconds later is only seen at the first.

- `--window`: how long the app is watched each time, in virtual seconds. A line that comes back more slowly makes the window longer by itself
  (two rounds of it, at most 20 s); one that has not come back yet when the check begins does not.
- An app that means to stop (`vr::log::fatal` when a sensor goes missing) is reported as a crash or a hang. Whether that is right is yours to say.
  At power-up only the end counts: the app may wait or restart until the part is there.
- In the workbench: "Try failures" above the board. For agents: the tool `try_failures`; in an evaluation task the check `stress: pass`.
- Limits: parts on plain pins and network services stay as they are; what docs/limits.md says about `fault` and `power` holds here.
- Flash: erases are seen on Renode and QEMU, not on esp-emulator. On Renode the cut is exactly at the end of the erase; on QEMU up to 2 ms later, so an app that writes the
  sector again at once may pass there. A kept value is only noticed when the app prints it at its start. An app that saves rarely erases nothing while it is watched:
  give a longer `--window`, or the scenario key `flash_years` in a long run.
- Checked against five kinds of app on QEMU, esp-emulator and Renode, and three that keep a number (spikes/flash-save): `python3 checks/stress_kinds.py`.
