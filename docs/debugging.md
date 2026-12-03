# Debugging firmware in a simulation

`simora run <scenario> --gdb PORT` opens the engine's own GDB server on 127.0.0.1:PORT (QEMU `-gdb`, Renode
`machine StartGdbServer`) and holds the firmware before its first instruction until a debugger connects; then
the scenario runs as usual, its steps and parts included (plan S3-08e).

```bash
python -m simora run spikes/i2c-env/sim/scenario-esp32c3.yaml --gdb 3333
# in another terminal
riscv32-esp-elf-gdb spikes/i2c-env/.pio/build/esp32c3/firmware.elf \
  -ex "target remote 127.0.0.1:3333" -ex "break app_main" -ex "continue"
```

GDBs: `riscv32-esp-elf-gdb` (ESP32-C3), `xtensa-esp32-elf-gdb` / `xtensa-esp32s3-elf-gdb` (ESP32, S3),
`arm-none-eabi-gdb` (STM32, i.MX RT); PlatformIO installs them under `~/.platformio/packages`.

## VS Code

With the C/C++ extension (`cppdbg`), start `simora run ... --gdb 3333` first, then:

```json
{
  "name": "Simora (ESP32-C3)",
  "type": "cppdbg",
  "request": "launch",
  "program": "${workspaceFolder}/.pio/build/esp32c3/firmware.elf",
  "cwd": "${workspaceFolder}",
  "MIMode": "gdb",
  "miDebuggerPath": "${env:HOME}/.platformio/packages/tool-riscv32-esp-elf-gdb/bin/riscv32-esp-elf-gdb",
  "miDebuggerServerAddress": "127.0.0.1:3333",
  "stopAtConnect": true
}
```

## What works, measured 2026-12-03

- ESP32-C3 on QEMU (`spikes/i2c-env`): connect at the reset vector, a breakpoint on `app_main` hits, backtrace,
  continue; the scenario then passes. QEMU's run control needed one change: a debugger's stop no longer counts
  as the end of a time slice (`simora_clock.c`, RUN_STATE_DEBUG; patch 0001).
- BlackPill on Renode (`spikes/i2c-sht4x-early`): a breakpoint on `main` hits, expressions print, continue; the
  scenario then passes (see the Renode note below for stepping).
- Stepping on QEMU (`next`, `step`, `stepi`, Ctrl-C) works across time slices since 2026-12-03. Before, the
  pause between two slices reached GDB as a SIGINT and Simora then resumed the CPU behind GDB's back; the first
  `next` failed. Now the GDB stub does not report the slice clock's own pauses (`gdb_slice_pause`, patch 0001),
  a Ctrl-C during such a pause is answered at once, and Simora resumes only a CPU it paused itself: while GDB
  holds it (before the first `continue`, at a breakpoint, after Ctrl-C) the next slice waits for GDB.
  `python checks/gdb_slices.py` checks these cases with exact timing (ESP32-C3, a minimal GDB client).
- Renode (checked 2026-12-03 with `checks/gdb_slices.py` on the BlackPill and with arm-none-eabi-gdb 8 and 13:
  breakpoint, `stepi`, `nexti`, `continue`, Ctrl-C): with `--gdb` the emulation runs free and Simora follows its
  clock (`machine ElapsedVirtualTime`, polled every 2 ms) instead of running it in slices, because every slice
  end reached Renode's own GDB stub as a stop GDB had not asked for. A step then happens a few ms late (the
  report's `engine_overshoot_max_s`; 11 ms in `spikes/i2c-sht4x-early`, which passes, and its twin fails).
  Renode's stub sends one `S05` when the emulation starts; GDB takes it. Known Renode quirk: the first single
  step after a Ctrl-C answers twice, so a raw protocol client sees its replies one behind.
- Virtual time stands still while GDB holds the CPU (both engines), so scenario timeouts do not run out while
  you look.

## ESP32 notes (same as on hardware)

- Load the ROM symbols, or `next` stops in ROM code with "Cannot find bounds of current function" (seen in
  `__extendsfdf2` behind a `%f` log line): `add-symbol-file ~/.platformio/packages/tool-esp-rom-elfs/esp32c3_rev3_rom.elf`
  (`esp32_rev0_rom.elf`, `esp32s3_rev0_rom.elf` for the other chips).
- Single steps run with interrupts masked (QEMU's default, like OpenOCD's `maskisr`), so stepping inside a
  FreeRTOS busy-wait that waits for an interrupt (`port.c`, `crosscore_int_ll_get_state`) never leaves it; set a
  breakpoint after it and `continue`.
- `stepi N` costs one GDB round trip per instruction: 300 000 took about four minutes.
