# Lessons from Verino (phases A and B, Nov 2026)

What the Verino work taught about simulating and testing firmware without hardware. Each item says what
happened and what Tezgah should do about it.

## Renode 1.15.3 (STM32F4 platform)

The run in Verino's `tests/renode` (copied to `spikes/renode-stm32`) loads the ELF, attaches Renode's
`SPI.SPILoopback` to SPI2, sends UART bytes with `WriteChar`, writes the log UART to a file and parses
`RENODE <name> PASS|FAIL` lines; 8/8 checks pass.

- **Not modelled:** SPI TX DMA (`TXDMAEN`), UART DMA (`CR3`), the F4 ADC. Firmware that uses them hangs
  or times out. Verino added build switches to run without them (`VR_SPI_DMA_MIN=0xFFFFFFFF`,
  `VR_UART_RX_DMA=0`).
  → Tezgah: keep a per-engine **coverage table** (peripheral × feature) and refuse early with a clear message
  ("this firmware enables SPI1 TX DMA; Renode 1.15.3 does not model it") instead of a timeout.
- **Left-over bytes:** after a DMA attempt failed, bytes queued in Renode's SPI model corrupted the next
  transfer. The cause looked like a firmware bug until DMA was switched off.
  → Tezgah: reset bus-model state between test cases, and print the engine's queue state in the report
  when a transfer mismatches.
- **I2C master (STM32F4_I2C), found in S0-02:** the model asks the device for one byte per transfer
  (`Read(1)`) and serves the rest of a multi-byte read from what that call returned. With a device that
  answers exactly what was asked, HAL's 2- and 3-byte reads silently return zeros and reads of 4+ bytes
  time out; CR1 bit 11 (POS, used by HAL for 2-byte reads) is unmodelled. It never calls
  `FinishTransmission`, so the device sees no stop condition.
  → Tezgah's Renode bridge answers each read with a block (`readAhead`, right for register devices, wrong
  for FIFO devices) and treats the next command as the end of a write. Silent zeros are the worst kind of
  engine gap: every bridge gets a probe test (reads of 1..N bytes against known data) before it is trusted.
- **Timers:** timers ran at a fixed 10 MHz, not the clock the firmware configured; code that derives the
  prescaler from the measured clock still worked, code with hard-coded values would not.
  → Tezgah: record the engine's clock assumptions per platform and check them in a golden test.
- **Virtual time:** `emulation RunFor "0.3"` then stimuli then `RunFor "8"` works but is coarse; the
  script, not the firmware, decides when input arrives.
  → Tezgah: scenario steps with virtual timestamps, executed by the runner, not hand-written monitor scripts.
- **Monitor over TCP (`-P port`), found in S0-06:** the monitor speaks telnet. It opens with DO BINARY,
  WILL ECHO, WILL SGA, WONT LINEMODE and, unanswered, waits about 13 s before the first prompt; answering
  cut start-up from ~16 s to ~3.5 s (a scenario from 24.8 s to 8.6 s wall). A command sent before the
  first prompt loses its first characters. `RunFor` in 0.1 s slices costs little (about real time).
  → Measure start-up separately from run time; a slow start is often a protocol wait, not the engine.
- **Robustness:** a wall-clock `timeout 300` around the engine and an explicit `DONE n/m` line were needed
  to tell "failed" from "hung" from "never started".
  → Tezgah: every run has a virtual and a wall-clock limit; the report always says which ended it.
- **Versions:** a newer Renode build was not tried; downloading and running new binaries needs the
  maintainer's approval in this environment.
  → Tezgah: pin engine versions; upgrading an engine is a recorded change with the golden tests re-run.

## Native (host) simulation in Verino

- Register-file I2C devices (`i2c_device(addr)`) plus replay scripts let drivers be tested on the host in
  milliseconds, under ASan and UBSan. A BME280 model computed the expected values independently of the
  driver (T 25.0825 °C, P 100 653.27 Pa, H 55.0007 %).
  → Tezgah: the same register-file idea is the model format; the host model and the engine model should be
  one source.
- A guessed expected value (humidity) was wrong; the model's value was right.
  → Expected values come from the model or the datasheet formula, never typed in by hand.
- Two tests could never fail (`or True`, `if False else True`) and were found only by review.
  → Every scenario has a negative twin in the model test suite (break the firmware or the model, see it fail).
- Simulated clock, pin edges, log capture and a fatal-error hook made failures readable.
  → Report the last log lines and bus transactions before a failure by default.

## Process

- An executable decision list (`decisions.yaml` + `design_check.py`) kept code and design in step; it even
  caught forbidden words in comments.
  → Tezgah gets the same from S1.
- Size and behaviour claims were only trusted when measured; a size re-run found a RAM regression that the
  flash-only check had missed.
  → Check every number the product shows (run time, coverage) in CI, not once.
- A setup error (engine not found) first surfaced as exit 1, the code for "test failed". An agent would
  have started fixing firmware.
  → Exit codes: 0 pass, 1 fail, 2 could not run; setup errors never look like test failures.
- Wrong arguments to a shell glob (`rm sdkconfig.*`) deleted tracked files once; git restored them.
  → Scripts delete exact paths only.
- Simulators hide hardware facts (DMA, clocks, analogue). Verino's hardware check (A-12) is still needed;
  the sim narrows what the hardware check has to cover but does not replace it.
