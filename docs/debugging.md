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
  scenario then passes.
- Not yet: stepping (`next`, `step`) on QEMU loses the connection when the step crosses a slice end; use
  breakpoints and `continue`. Stepping on Renode is not checked. Virtual time stands still while the CPU is
  stopped, so timeouts in the scenario do not run out while you look.
