# Lessons from Verino (phases A and B, Nov 2026)

What the Verino work taught about simulating and testing firmware without hardware. Each item says what
happened and what Simora should do about it.

## Renode 1.15.3 (STM32F4 platform)

The run in Verino's `tests/renode` (copied to `spikes/renode-stm32`) loads the ELF, attaches Renode's
`SPI.SPILoopback` to SPI2, sends UART bytes with `WriteChar`, writes the log UART to a file and parses
`RENODE <name> PASS|FAIL` lines; 8/8 checks pass.

- **Not modelled:** SPI TX DMA (`TXDMAEN`), UART DMA (`CR3`), the F4 ADC. Firmware that uses them hangs
  or times out. Verino added build switches to run without them (`VR_SPI_DMA_MIN=0xFFFFFFFF`,
  `VR_UART_RX_DMA=0`).
  → Simora: keep a per-engine **coverage table** (peripheral × feature) and refuse early with a clear message
  ("this firmware enables SPI1 TX DMA; Renode 1.15.3 does not model it") instead of a timeout.
- **Left-over bytes:** after a DMA attempt failed, bytes queued in Renode's SPI model corrupted the next
  transfer. The cause looked like a firmware bug until DMA was switched off.
  → Simora: reset bus-model state between test cases, and print the engine's queue state in the report
  when a transfer mismatches.
- **I2C master (STM32F4_I2C), found in S0-02:** the model asks the device for one byte per transfer
  (`Read(1)`) and serves the rest of a multi-byte read from what that call returned. With a device that
  answers exactly what was asked, HAL's 2- and 3-byte reads silently return zeros and reads of 4+ bytes
  time out; CR1 bit 11 (POS, used by HAL for 2-byte reads) is unmodelled. It never calls
  `FinishTransmission`, so the device sees no stop condition.
  → Simora's Renode bridge answers each read with a block (`readAhead`, right for register devices, wrong
  for FIFO devices) and treats the next command as the end of a write. Silent zeros are the worst kind of
  engine gap: every bridge gets a probe test (reads of 1..N bytes against known data) before it is trusted.
- **Timers:** timers ran at a fixed 10 MHz, not the clock the firmware configured; code that derives the
  prescaler from the measured clock still worked, code with hard-coded values would not.
  → Simora: record the engine's clock assumptions per platform and check them in a golden test.
- **Virtual time:** `emulation RunFor "0.3"` then stimuli then `RunFor "8"` works but is coarse; the
  script, not the firmware, decides when input arrives.
  → Simora: scenario steps with virtual timestamps, executed by the runner, not hand-written monitor scripts.
- **Monitor over TCP (`-P port`), found in S0-06:** the monitor speaks telnet. It opens with DO BINARY,
  WILL ECHO, WILL SGA, WONT LINEMODE and, unanswered, waits about 13 s before the first prompt; answering
  cut start-up from ~16 s to ~3.5 s (a scenario from 24.8 s to 8.6 s wall). A command sent before the
  first prompt loses its first characters. `RunFor` in 0.1 s slices costs little (about real time).
  → Measure start-up separately from run time; a slow start is often a protocol wait, not the engine.
- **Robustness:** a wall-clock `timeout 300` around the engine and an explicit `DONE n/m` line were needed
  to tell "failed" from "hung" from "never started".
  → Simora: every run has a virtual and a wall-clock limit; the report always says which ended it.
- **Versions:** a newer Renode build was not tried; downloading and running new binaries needs the
  maintainer's approval in this environment.
  → Simora: pin engine versions; upgrading an engine is a recorded change with the golden tests re-run.

## Espressif QEMU 9.2.2 (ESP32), found in S0-04

- **What works:** ESP-IDF 6.1 and Verino boot unchanged from a merged 4 MB flash image. Modelled: I2C0/1
  (multi-byte reads correct, unlike Renode), 4 SPI, 3 UART, GPIO, LEDC, RMT, PCNT, TWAI, timers. The
  `esp32` machine itself puts a TMP105 at 0x48 on I2C0 (25 C).
- **No outside devices:** the I2C buses are not reachable with `-device` (a comment in
  `hw/xtensa/esp32.c` says why). An attempt looked accepted only because a grep hid QEMU's error.
  → Simora patches the machine (bridge per chardev) and keeps the patch with a build script. Always read an
  engine's whole stderr when trying an option.
- **Stop between write and read:** ESP-IDF 6.1's I2C master sends `W reg | stop | R n | stop`, not a
  repeated start. Device models keep their register pointer across a stop.
- **Nagle:** each byte read is one round trip; a line written in two pieces plus no `nodelay` cost 44 ms
  per byte (the firmware's 50 ms bus timeout fired, the driver retried forever). One write per line and
  `nodelay=on` (and TCP_NODELAY on the model side): 0.2 ms.
  → Every bridge sets no-delay on both ends; a per-byte time is part of the bridge probe test.
- **No RunFor:** QEMU has no "run for N ns". Simora's `simora-clock` arms a QEMU_CLOCK_VIRTUAL timer and
  starts the VM. Calling `vm_stop` from that timer hung (it can run in a vCPU thread): the timer only
  requests the stop, and the answer is sent from a run-state handler. Stops land ~0.5 ms after the slice;
  the runner uses the engine's reported time, not its own sum.
- **Determinism (S1-02):** without `-icount` the firmware's bus traffic was the same but times jittered by
  ~1 ms between runs. With `-icount shift=N,sleep=off` the behaviour is identical every run; shift 3 took
  15 s, 5 about 4.6 s, 7 about 2 s for the scenario (larger shift = slower virtual CPU, less host work).
  QEMU still stops ~2 ms after a slice by a varying amount, so the runner tags outputs with the slice end
  and reports the largest delay. → Compare a trace without its timestamps first: it tells "the firmware
  behaves differently" apart from "the clock label moved".

## LabWired 0.26.0, found in S0-05

- Builds from source with the local Rust (1.97; it pins 1.95) in 11.5 min on 2 cores; 2.2 GB of build
  output, so delete `target/` after copying the binary.
- Test scripts look like Simora's: firmware + system manifest + assertions, exit 0/1/2, `stimuli:` with
  `after_cycles` triggers (schema 1.2). Steps above 50 M need `wall_time_ms` in the script.
- Triggers count cycles, not seconds: my first stimulus fired before the firmware's first reading.
  → Simora keeps seconds in scenarios and converts per engine.
- Its fidelity document is candid about gaps (ESP32 ROM/IDF thunks); reading it first predicted the
  ESP-IDF crash exactly. → Simora gets a coverage table of the same honesty (S1-02).

## Network, found 2026-11-20

- QEMU's `open_eth` works with ESP-IDF 6.1 (only `esp_eth_phy_new_generic` is left in the framework). The
  "add mac address to filter not supported" errors at start are harmless.
- A test HTTP server left running from an earlier command held the port; the next one exited and the old
  one answered. → The runner should own the services it needs (S1-09), on free ports.
- QEMU `guestfwd=tcp:IP:PORT-cmd:...` starts the command once per guest connection: a tiny pipe helper
  gives fixed in-guest service addresses while the host ports stay free (parallel runs).
- Network timing follows host time even with `-icount`: the same MQTT scenario saw its first message at
  2.5 s in one run and 4.5 s in the next. → Generous `within` windows for network steps.
- ESP-IDF reports a lost IP only after a 120 s timer; applications want the link drop at once. Verino's
  `vr::net` reports link down from the Wi-Fi/Ethernet event (1.4 s after `set_link off` in QEMU).
- The first MQTT scenario found that `vr::format` lacked `%.*s`, and the new test found (under ASan) that
  `%.Ns` read one byte past data without a NUL. Both fixed in Verino.
- Verino's library is not archived, so any `.cpp` in it is linked into every program; one that touched
  `esp_wifi` added the Wi-Fi start-up code everywhere (+2.5 KB). → Optional features with heavy
  dependencies go header-only (Verino D-050).

## GPIO, found 2026-11-20 (S1-04)

- Espressif QEMU's ESP32 GPIO model ignores every write and reads only the boot strap; its interrupt line
  is not wired. Simora's patch adds the registers ESP-IDF's gpio driver uses (OUT/ENABLE/IN, STATUS,
  per-pin type and enable, PRO/APP masks) and wires the line; ESP-IDF's ISR service worked on the first run.
  The ESP32-S3 inherits the type with another register layout, so the model is on for `esp32` only.
- Renode: a peripheral at `@ none` cannot be named from the monitor or from a later platform description;
  create and wire it in one description and let it write a file. SYSCFG EXTICR is not implemented (EXTI
  lines stay on port A): a button on another port gets no interrupt.
- While the guest idles, `-icount` jumps to the guest's next timer and Simora's stop lands up to ~95 ms late
  (multiples of the 10 ms tick). Inputs applied at a stop then moved a press across a tick and changed the
  run. → Inputs with a time are scheduled in the device at the start; runs became byte-identical (5 of 5).
  Pin expectations use event times, not list positions, for "after this step".
- With `sleep=off` virtual time also races ahead while the guest waits on the host network (a forwarding
  helper starting), and a 3 s HTTP timeout could expire first (1 run in ~5). Network boards run
  `sleep=on`. Right after a link comes back the first connection may fail, as on real Wi-Fi: scenarios
  allow one retry period.
- A twin generated by a text replacement that matched nothing was an exact copy and "passed": the twin
  check exists for this. The generic check reads the expected failing step from the twin's first line.

## SPI, found 2026-11-20 (S1-03)

- Espressif QEMU's ESP32 SPI model was written for the flash: no DMA, and one buffer index shared by MOSI
  and MISO. ESP-IDF's spi_master uses DMA for every transfer when the bus has a channel (Verino asks for
  `SPI_DMA_CH_AUTO`), so no byte ever moved. Simora's patch adds the ESP32's in-peripheral DMA (lldesc
  lists from DMA_OUT_LINK / DMA_IN_LINK, low 20 bits of a DRAM address; ESP-IDF starts an in link at
  address 0 as a silicon workaround, read as "no link"), full and half duplex, and a 4 KiB read across two
  descriptors passes.
- ESP-IDF writes the command length as -1 (15) when a transaction has no command; Espressif's rule "a
  command length means a command" (kept for the flash host) sent two stray bytes first on SPI2/3.
- Chip select is a plain GPIO in Verino and most drivers. QEMU: the GPIO model calls a hook on every
  driven output change, synchronously from the vCPU, so the select reaches the model process in order with
  the bytes. Renode: its STM32 SPI holds one peripheral per bus and has no chip select; Simora's peripheral
  stands for the whole bus and takes the CS pins as GPIO inputs, wired in one platform description.
- Both engines report a pin's output latch (0) before the firmware makes it an output: every part on the
  bus looked selected and the ADC answered during the flash's ID read (MISO ANDed to FC 00 00). A chip
  select now counts once the firmware has driven it high, as a pull-up would hold it on a board.
- Renode's STM32 SPI without DMA is enough for Verino's polled transfers; long transfers need
  `VR_SPI_DMA_MIN=0xFFFFFFFF` (the TX DMA gap above). 4 KiB polled: one socket round trip per byte, ~0.5 s.
- An expectation with the default `new: true` skips lines printed in the same slice as the line the step
  before matched; the SPI scenarios use `new: false` for lines printed together.
- ESP32 boot-log timestamps differ by tens of ms between runs (1162 vs 1230 ms); application output and
  the bus trace were identical in 3 of 3 runs.

## Models with outputs and pictures, found 2026-11-20 (S1-05)

- Model output lines (LIS3DH INT1): the model holds a level, the runner drives the board pin between time
  slices (`lines: {int1: PA3}` on the part). A line the firmware's read pulled low is driven low first, then
  the model gets a tick: a new sample raises it again. The firmware sees a rising edge per sample, at most
  one per 0.1 s slice; the output data rate is not modelled (the bus has no clock).
- Renode's I2C bridge reads ahead (32 bytes): a read that began at STATUS ran over the data registers and
  consumed the sample, so ZYXDA never came back. Side effects of reads only fire when the read began at the
  data register (`read_start`).
- The Verino LIS3DH driver sets bit 7 on multi-byte register addresses; the model has `increment_bit` for
  I2C and SPI (default SPI protocol: read bit, increment bit).
- YAML 1.1 reads a bare `on:` key as the boolean True: the scenario key is `powered`.
- SSD1306: the model keeps GDDRAM and applies remap/scan/inverse/on, shows the picture as the common 0.96"
  module does (A1h + C8h upright), writes `<part>.png` and `displays` into the report, and checks lit pixels
  per region or the picture's sha256 (golden). Both engines drew the same picture bit for bit.
- First driver defect found by looking at a picture: verino-drivers/drivers/ssd1306/src/font5x8.h (generated
  from PIL's default font) loses the right column of many glyphs ("Hello" shows as "Fellc", "READY" as
  "FEACY"). The text is readable only by guessing; the driver's tests could not see it. Not fixed here (other
  repository).

## Native (host) simulation in Verino

- Register-file I2C devices (`i2c_device(addr)`) plus replay scripts let drivers be tested on the host in
  milliseconds, under ASan and UBSan. A BME280 model computed the expected values independently of the
  driver (T 25.0825 °C, P 100 653.27 Pa, H 55.0007 %).
  → Simora: the same register-file idea is the model format; the host model and the engine model should be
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
  → Simora gets the same from S1.
- Size and behaviour claims were only trusted when measured; a size re-run found a RAM regression that the
  flash-only check had missed.
  → Check every number the product shows (run time, coverage) in CI, not once.
- PlatformIO deletes every environment's build output when `platformio.ini` changes; the runner's
  "firmware not found ... build it first" (exit 2) caught it.
- A setup error (engine not found) first surfaced as exit 1, the code for "test failed". An agent would
  have started fixing firmware.
  → Exit codes: 0 pass, 1 fail, 2 could not run; setup errors never look like test failures.
- A 30 s wait for the page's catalog ran out on a busy runner (run 52756780223). The server read some 2500 scenario files for every page, on its event loop, and the time grew with
  each scenario added. → Look at what the server does before giving a check more time; nothing slow on the event loop (tests/test_proof.py).
- Wrong arguments to a shell glob (`rm sdkconfig.*`) deleted tracked files once; git restored them.
  → Scripts delete exact paths only.
- Simulators hide hardware facts (DMA, clocks, analogue). Verino's hardware check (A-12) is still needed;
  the sim narrows what the hardware check has to cover but does not replace it.

## LabWired device files (S1-06)
- `model: labwired.<file>` reads LabWired's `configs/devices/<file>.yaml` (MIT, (c) 2026 Andrii Shylenko, from
  `LABWIRED_DEVICES` or the `ext/labwired` checkout). The interpreter is ours, written from their format; the
  files are theirs and are not copied into this repository. Keep their licence notice if files are ever shipped.
- Their BME280 runs integer pipelines (`derived`: quantize/integer/invert) to find raw ADC values; semantics that
  matter: i64 division truncates toward zero, rounding is half away from zero, `invert` is a binary search with a
  predecessor tie rule.
- Coverage today: 2 of 49 `i2c_device` files (bme280, tmp117). The refusals name the missing feature (rules,
  commands/crc8, bits, page registers, data_ready...); `--survey` counts them. Widen by feature, most files first.
- Inputs use their names (`temperature`, `humidity`, `pressure` in hPa), not ours.

## Verino contract (S1-07)
- Verino consumes Simora's `report.json` (format 1) and writes Simora's board file; neither side imports the other.
  `sim` needs a clean pass (no failed step, engine named) and a driver list from the person: a report does not say
  which drivers its scenario exercised, so `hwcheck.py sim` takes `--driver`.
- The board file names parts after the brief's devices (`env`), not after models, so scenario steps use those names.
- Only esp32 (QEMU) boards; SPI parts need a chip-select pin and are left as a comment in the file.

## Servers on the device (S1-11)
- QEMU user networking: `hostfwd=tcp:127.0.0.1:<host>-:<guest>` reaches the guest (10.0.2.15 after DHCP). The host
  connects before the guest listens, so the request retries; virtual time must keep advancing meanwhile, hence the
  thread and the QUANTUM loop. Replies are not timestamp-exact (network follows host time, see network.md).
- Only HTTP so far; raw TCP and UDP would be the same forwarding with another step kind.

## OTA in QEMU (S1-12, Verino C-18)
- A full update works in Espressif's QEMU: esp_https_ota over the emulated Ethernet (plain HTTP allowed with
  CONFIG_ESP_HTTPS_OTA_ALLOW_HTTP), flash writes to ota_0, restart, rollback state PENDING_VERIFY, mark valid.
  ~620 KB in 3.5 s virtual / ~20 s wall.
- PlatformIO takes the partition table from `board_build.partitions`, not from sdkconfig: with only
  CONFIG_PARTITION_TABLE_TWO_OTA the build has the single-app table and esp_https_ota finds no OTA slot.
- SNTP is not testable yet: slirp's guestfwd is TCP only; an NTP stub would need UDP 123 on the host.

## Sleep is not in Espressif's QEMU (S2-01)
- `esp_light_sleep_start` and `esp_deep_sleep_start` crash in `rtc_sleep_pd` (RF front-end registers at
  0x3FF5D000 are unmapped). Sleep code is checked on the native backend and on boards until S2-01.
- (S2-01, done) The model is in the QEMU patch now. Three things mattered: ESP-IDF only adds the RTC time slept
  to esp_timer if the TIMG counters stood still (they do on the chip, APB clock off), the interrupt watchdog
  must stand still too or it resets the chip right after the wake-up, and stalling the CPUs during sleep made
  QEMU's idle warp jump over Simora's slice ends (3.4 s late) while letting them spin keeps stops exact (until patch 0029).
- ESP32-S3 (patch 0014): the ESP32's model with the C3's register layout; RTC GPIO n is GPIO n. ESP-IDF wakes the chip about 1 ms early by its own
  estimate of the wake-up, so a light sleep of 500 ms may measure 499.
- ESP32 ADC stream (patch 0014): ESP-IDF drives I2S0 for it; what matters is SARADC_CTRL.DATA_TO_I2S, CONF.RX_START, the in-link, RXEOF_NUM (words of two
  samples) and IN_SUC_EOF; the rate is 160 MHz / CLKM divider / RX_BCK_DIV / 2.

## Renode 1.17.0 (2026-11-20)
- Drop-in for Simora: the C# bridges (I2C, SPI, GPIO watch) compile under its .NET build (Mono is gone, C# 12);
  all STM32 scenarios, twins, the bridge probes and Verino's `tests/renode` (8/8) pass, about as fast as 1.15.3.
- Broke one thing: STM32_GPIOPort now re-writes input pins on a mode change, and stm32f4.repl wires every port
  straight to the same EXTI lines, so configuring the LED port pulled EXTI line 0 low and the button's falling
  edge never came. Simora now loads a SYSCFG overlay (`engines/stm32f4-syscfg.repl`, ports routed through
  STM32_SYSCFG as in Renode's F7 platform); that also lets EXTICR pick ports other than A (the 1.15.3 gap;
  not yet checked with a firmware that uses another port).
- Still missing on STM32F4: SPI TX DMA and UART DMA (Verino's tests/renode built with DMA on: 2/8), F4 ADC
  (1.17's new ADC models are H7 and L5). I2C is now `STM32F1_I2C` on the F4 platform; reads still need the
  read-ahead bridge.
- Two included C# files with a class of the same full name: `include` says nothing, and Renode leaves out the types of the second file from that
  class on ("Error E04: Could not resolve type" at the platform). Which types are lost depends on the namespace order. Text that `model_file` puts into
  several files gets a class name per file (30 Dec 2026: RT1064 or nRF52840, then a NuMicro, in a Renode kept warm by the workbench).
- Renode 1.17 keeps a temp folder per process (`/tmp/renode-<pid>`: compiled C# peripherals, ~1.6 MB after a
  clean quit, ~100 MB when killed during start-up) and never removes it; the engine deletes its own on close.

## STM32F4 ADC and PWM on Renode (S2-05, S2-06)
- ADC: Renode has no F4 ADC; `engines/Stm32F4Adc.cs` models ADC1 the way STM32Cube's HAL drives it (single
  software-started conversions, resolution, alignment, EOC/EOCIE, VREFINT on channel 17 with TSVREFE) and the
  runner writes the factory VREFINT_CAL (0x1FFF7A2A) for 3.3 V, so `read_mv()` comes out calibrated (1.65 V ->
  2047, 1649 mV). Step `analog: {PA1: 1.65}`. Not modelled: scan/continuous sequences, external triggers, DMA
  (Verino's AnalogStream still needs a board).
- PWM: Renode 1.17's stm32f4.repl routes timer channels to the pins' alternate functions (1.15.3 does not), so
  the GPIO watcher sees PWM edges; `expect: {pwm: {pin, duty: [lo, hi], hz: [lo, hi]}}` measures the last full
  period. The platform fixes the timer clock at 10 MHz: board `timer_hz` (Verino F411: 100000000) rewrites it in
  a copy of the platform file before the timers exist. Setting `Frequency` from the monitor afterwards moves the
  period but not the compare channels (a 1.5 ms servo pulse came out 14.8 ms).

## STM32F4 DMA (S2-07)
- Renode's STM32DMA moves a memory-to-peripheral block the moment the stream is enabled. Verino (as RM0383 asks)
  enables both streams, then RXDMAEN and TXDMAEN: the whole TX block went out before RX DMA was on, the SPI model's
  4-byte receive buffer overflowed and the transfer never completed. The UART receive ring had no request at all.
- `engines/Stm32F4Dma.cs` asks the peripheral, the way the chip's request lines do, but by reading its registers
  over the system bus (TXE/RXNE and the DMA enable bits of SPI, USART, ADC1), round robin one item per stream, so
  full-duplex SPI alternates TX and RX. Waiting streams are polled every 50 us of virtual time. No wiring of
  request signals needed, so it does not depend on what each Renode version exposes.
- Works on 1.17; on 1.15.3 the SPI DMA cases still fail (3/8), not investigated.

## Other STM32 families (S2-10)
- Renode's stm32g0.repl places the F4 EXTI model at the G0 EXTI address (its comment says the registers do not
  match). STM32Cube's G0 HAL writes RTSR1/FTSR1 at 0x00/0x04 and EXTICR at 0x60, so no GPIO interrupt reached
  the NVIC. `engines/Stm32G0Exti.cs` models the G0 layout (RPR1/FPR1, EXTICR, IMR1/IMR2) with one input per
  port pin (64 + 16 * port + pin), so ports no longer share a line. Checked: without it the press is not seen.
- stm32l151.repl's EXTI matches the F4 layout but has no SYSCFG and wires ports A/B straight to the shared lines
  (C only line 11): the F4 SYSCFG overlay works there at 0x40010000.
- SysTick is fixed in the platform files (G0: 72 MHz, L1: 32 MHz) while the firmware after reset runs at 16 MHz
  (HSI) and 2.097 MHz (MSI): HAL_GetTick ran 4.5x / 15x fast. Board `systick_hz` rewrites it in the platform copy.
  The L1 platform has no RCC model (reads 0), so a firmware that waits for PLL ready hangs: run the L1 on MSI.

## ESP32 pin wake-up (S2-01b)
- A wake pin already at its level when the sleep starts wakes the chip at once (chip and model alike). Verino's
  sleep example first logged "deep for 1000 ms" while the button that ended the light sleep was still held, so
  the deep sleep ended immediately with cause "button" and the scenario raced against QEMU's tens-of-ms timing
  spread. The example now waits for the release; the scenario holds the button 100 ms.
- RTC IO was an unimplemented device: EXT0's pin select (RTC_IO_EXT_WAKEUP0) read back 0. The RTC_CNTL model now
  owns the RTC IO block as plain registers; RTC GPIO n maps to the GPIO of the TRM table (GPIO0 = RTC GPIO 11).

## UDP services (S2-02)
- slirp's guestfwd is TCP only, and its outbound UDP to 10.0.2.2 lands on fixed host ports (123 needs root and
  allows one run at a time). QEMU's filter-redirector (net/filter-mirror.c) moves frames instead: on the netdev's
  rx queue (guest -> slirp) outdev sends every frame to the runner and indev takes back the ones it does not
  answer; on the tx queue (slirp -> guest) indev injects the answers. Framing: 4-byte big-endian length + frame.
  `-nic user,id=...` names the netdev for the filters.
- Answers come from slirp's MAC scheme (52:55 + IPv4 address), so the guest's ARP cache stays consistent; the
  runner answers ARP for the services' address itself (slirp does so only when a guestfwd uses that address).
  UDP checksum 0 (none) is accepted by lwIP over IPv4.

## ESP32 RMT (S2-03)
- The runner rounded pin event times to 1 us: fine for PWM and buttons, but a WS2812 bit is 0.3 / 0.9 us, so
  every pulse came out 0 or 1 us and the frame decoded to wrong colours. Times are now kept to the ns.
- Peripheral outputs need the GPIO matrix: the GPIO model keeps FUNC_OUT_SEL and the RMT model reports each
  level change on the pins that select its signal (87 + channel), stamped with the item's exact virtual time
  (computed in ps over the frame), not the time the QEMU timer happened to fire.

## STM32 software reset in Renode (S2-09)
- NVIC_SystemReset resets the machine and then runs its `reset` macro; with none ("macro simora.reset is not
  registered") the CPU fetched its vectors from 0x0 and ran off into nothing. The engine sets the macro to
  `sysbus LoadELF <firmware>`: vectors and code come back, flash outside the ELF (a settings store) is kept.
- Renode's flash starts as zeros, not 0xFF: a flash store must not take an all-zero sector for written data
  (Verino's store checks for its magic word and erases on first use).
- STOP mode wake-up by the RTC timer: STM32F4_RTC sets WUTF but its WakeupIRQ is unconnected in stm32f4.repl,
  so nothing reached the NVIC and WFI waited forever. The overlay now has `rtc: WakeupIRQ -> exti@22`.

## SysTick clock on Renode's STM32F4 (2026-11-21)
- stm32f4.repl fixes SysTick at 72 MHz; Verino (and most F411 projects) run the core at 100 MHz, so HAL's 1 ms
  tick took 1.39 ms of virtual time and every delay_ms ran 39 % long. Scenarios hid it with generous windows;
  `spikes/pwm-hz` (three timed phases) showed it. Every STM32F4 scenario now sets board `systick_hz: 100000000`
  (S2-10's option); with it the phases land on the millisecond.

## W5500 model and same-slice output (2026-11-21)
- With the W5500 model DHCP, DNS and SNTP finish within one 100 ms Renode slice, so the next log line is
  already in the UART buffer when the previous expectation matches. An `expect` with the default `new: true`
  then misses it; lines that follow at once need `new: false` (net_time step 2, net_http step 3).
- Carrying sockets instead of frames keeps the model small (no TCP stack in Python): the host's own TCP talks
  to the services. The price is that the guest never sees retransmissions or a slow peer; those stay for
  hardware or a later frame-level model.
- Answers from a service thread arrive at host speed; waiting (host time, bounded) on the first RSR poll after
  a SEND made the arrival poll the same in every run.

## icount and two cores (2026-11-21, S2-01c)
- `-icount` puts both ESP32 cores on one instruction counter, run round-robin until the next timer deadline or
  the 100 ms kick. A core spinning for the other (ESP-IDF's IPC stall, spinlocks) burns its slice while the
  other core is frozen and virtual time runs on: 16 ms lost before a light sleep, 0.3 s at boot. Symptom: a
  gap in the device's register writes that ends exactly at the next timer event. Adding a debug timer hid it
  (shorter slices), which pointed at the scheduler. Fix: a 100 us kick under icount (QEMU patch).
- With the freeze gone, what is left of timing error is the shift: virtual MHz = 1000 / 2^shift
  (shift 5 = 31 MHz). Long instruction paths stretch by 240 / 31 on an ESP32; delays and timers stay right.

## STANDBY in Renode (2026-11-21)
- A low-power mode Renode does not model shows up as "the call returned": WFI is a plain wait, and SysTick (on
  the chip stopped in STANDBY) wakes it. `AddHookAtWfiStateChange` on the CPU sees every WFI; a peripheral
  model can halt the core there and decide the wake-up itself.
- A machine reset resets every model, including the ones in the chip's backup domain. Keep what must survive
  in the model that causes the reset (its Reset() knows why it runs) and patch reads of the other model with
  `SetHookAfterPeripheralRead` instead of rewriting it.
- `SetHook…PeripheralRead/Write` keeps ONE hook per unit and access width; a second one silently replaces the first. ClockTree.cs's read hook on
  the RCC took away the reset flags, and a watchdog restart of every F4 read as a power-on (found by the full run of 9ac4a7d). The later model
  asks the earlier one (`RccRead`, `RccWrite` of Stm32Iwdg.cs). After a change there run verino's watchdog, spikes/coverage and own-stm32.
  PinParts.cs and I2cHold.cs both hook a GPIO port's reads; five set-ups with a DS18B20 and a held bus on one port showed no harm.

## Waiting for host services (2026-11-21)
- A bounded host wait that makes a reply arrive on the same guest poll is good only once per request: a protocol
  without replies (MQTT QoS 0) otherwise pays the wait on every poll (213 s wall for 6 s virtual).
- lwIP in ESP-IDF answers FIONREAD only with CONFIG_LWIP_SO_RCVBUF; code that asks "how many bytes are there"
  must fall back to MSG_PEEK. The bug hid behind read-with-timeout code (HTTP) and showed with poll-style code.

## ESP-IDF drivers on Simora's SPI bridge (2026-11-21, S2-11)
- Verino's SPI drives chip select as a GPIO, so a bridge that watches pin levels worked; ESP-IDF's spi_master
  drives CS from the SPI unit through the GPIO matrix, or straight through IO_MUX on the native pin. Both
  needed modelling (SPI unit CS lines, IO_MUX MCU_SEL kept). First sign: an empty SPI trace.
- Real MACs pad frames to 60 bytes; ESP-IDF's W5500 driver checks the length and calls shorter ones corruption.
- Native tests on a simulated clock: a test thread that serves a socket must drain it after the client's loop,
  which finishes in microseconds of real time.

## Radios without a radio (2026-11-21, S2-12)
- The Wi-Fi pattern (D-050) carries over: when the emulator has no radio, keep the API and move the transport
  to something the emulator has (Ethernet), with the runner playing the other side. ESP-NOW took one header
  in Verino and one service in Simora.
- The runner needs to talk first for peer-to-peer protocols: the frame path now remembers the device's address
  per service, learnt from a hello the firmware sends at begin().
- QEMU's ESP32 eFuse is empty without a drive: MAC 00:00:00:00:00:00. A generated eFuse file with the factory
  MAC and its CRC8 (Dallas, 0x8C) makes MAC-dependent code behave as on a chip.

## A BLE controller model for NimBLE (2026-11-21, S2-13)
- ESP-IDF can run NimBLE without the chip's controller (CONFIG_BT_CONTROLLER_DISABLED + UART transport), so
  the simulator only needs an HCI controller on a UART: no radio model.
- HCI commands differ in how they are answered: most with Command Complete, some with Command Status and a later
  event (Read Remote Version, LE Read Remote Features, Disconnect), and Host Number Of Completed Packets with
  nothing. One wrong answer does not fail at once: the host pairs the next answer with the wrong command.
  Keeping the list of commands the host sent (report: ble_hci_commands) found it in one run.
- What looked like a hang was a short scenario: lock-free traces (esp_rom_printf) showed the main loop alive and
  the missing GAP event, which pointed at the controller, not the firmware.

## Reset reasons (2026-11-21, S2-14)
- A model that restarts the machine is only half a reset: the firmware also reads why it started. Renode's
  STM32F4_RCC returns CSR's power-on flags after every reset, so watchdog and software restarts looked like
  power-ons. State that survives a reset on the chip (reset flags, SBF, RTC flags) has to live in an object
  that is not reset with the machine, and reach the firmware through read hooks on the peripheral that owns it.
- A watchdog test needs a "nothing happens" check: the runner had only "this line comes"; `absent` waits the
  whole time and fails on the first match.

## A UART to a model (2026-11-21, S2-15)
- Renode's server socket terminal works both ways, but bytes from the socket reach the USART spread over
  virtual time, not as one burst: a Modbus master that gave up after 1.5 characters of silence (the standard)
  timed out on every answer while QEMU passed. Frames found by length plus a byte timeout of tens of ms (as
  libmodbus does) work on both engines and on real USB adapters; the wire log in the report showed the answers
  had been sent, which moved the search from the model to the delivery.
- QEMU takes UARTs in -serial order: one more device UART needs every lower one listed (`-serial null`).

## CAN on both engines (2026-11-21, S2-17)
- A model that completes a transmission inside the register write is faster than any real controller, and
  drivers notice: ESP-IDF 6's TWAI ISR asserted because the TX-done interrupt came before the driver had recorded
  the frame. Delaying the interrupt by one frame time fixed it without touching the driver.
- QEMU link properties are set by object path: a bus made with object_new and no parent set the link to NULL
  silently. Put such objects under /objects first.
- Renode: input from a host thread must enter the emulation at a synchronisation point
  (ExecuteInNearestSyncedState); HandleTimeDomainEvent with a timestamp taken on that thread never ran.
- YAML 1.1 reads the key `on` as true: scenario keys must avoid on/off/yes/no.

## ESP32-S3 on QEMU (2026-11-21, S2-18)
- A stock model can hang on start-up code it was never run with: ESP-IDF 6 calibrates the S3's ADC before
  app_main and polled an unimplemented register; the program counter of the hung CPU and addr2line found it in
  one step.
- Shared models carry the assumptions of the chip they were written for: QEMU's generic timer group expected
  the C3's WDT update latch, which the S3 does not have; the GPIO model needed the S3's register layout and an
  interrupt line QEMU had left unconnected.
- QOM: the parent object must be the first member of a state struct; a flag put before it broke the machine
  silently (QEMU died at the first GPIO access).
- A clock that does not follow its registers hides behind tolerant code (6/01): the cores stayed at 40 MHz, so a
  busy-wait took four times as long at 160 MHz. Buses, timers and a DHT's 1 ms pulse worked; 1-Wire's 15 us slots did not.
  With the registers kept, ESP-IDF took its real PLL path and waited for I2C_MST_BBPLL_CAL_DONE (0x6000E040 bit 24).

## ESP32-S3 buses (2026-11-21, S2-19)
- Compare register maps field by field before writing a model: the S3 I2C differs from the ESP32's only in
  its opcode numbers and command count, so a flag on the existing model was enough; GP-SPI and LEDC were
  rewritten, and both passed their first scenario because the layouts came from ESP-IDF's own headers.
- An unimplemented device is not neutral: reading 0 can be an invalid value the driver aborts on (LEDC clock
  select), not only a status bit it waits for.

## STM32G0 on Renode (2026-11-21, S2-20)
- A platform file can work for one firmware and not another: CubeMX's G0 code stayed on HSI16 and never read
  the PLL registers the Python stub answered wrongly; Verino's 64 MHz setup did. Test a platform with the
  clock tree the product will use.
- In a .repl, a second block for the same peripheral that connects a pin replaces that pin's earlier
  connection; it does not add one. Grep the merged platform for every link of a pin that misbehaves.
- Bridge workarounds belong to the model they work around: the I2C read-ahead fixed Renode's F1 I2C and broke
  its F7 I2C.

## STM32F103 on Renode (2026-11-21, S2-21)
- A platform that "loads" is not a platform that runs vendor code: each missing piece (RCC ready bits, a
  read-back of FLASH_ACR, the bit-band alias) failed silently into a slower clock, found by the timing of the
  log lines (three feeds 600 ms apart arrived in 0.2 s) and then by tracing the peripheral accesses.
- When firmware and model disagree, check the reference manual before changing either: BSRR on an input pin is
  ignored only by the model, so the firmware change (ODR) had to stay correct on the chip.
- The F1 port has no MODER and OTYPER: MODE and CNF sit together in CRL/CRH, IDR is at 8, ODR at 0xC. Until 2026-12-22
  the single-wire parts skipped the F1's mode registers, so an open-drain pin read its own ODR and a DS18B20 never
  answered; drivers that release the line by switching to input (DHT, HX711) worked without it. `WatchMode` knows both.

## STM32 platforms from stm32-data (2026-11-21, S2-22)
- Renode's models follow IP versions, so a chip is its peripheral list plus a small rule set per family; the
  hand-made platform copies held the same knowledge in regex patches, which did not carry over to a new chip.
- Write every connection of a source in its own block and merge shared NVIC lines with CombinedInput: Renode's
  files connect two timers straight to one NVIC line (the last one to change wins) and repeat a pin in a later
  block (which replaces the earlier link). Generated, both problems are gone by construction.
- Renode's STM32F1AFIO wants exactly seven ports (A-G) whatever the package; the F1 die has them at fixed
  addresses, so the generator always declares them.
- The proof of a generator is the old matrix on the new output plus a chip nobody patched by hand: the 62
  scenarios passed unchanged, then F401RE ran from its data file with no Simora change at all.

## STM32L4 from rules (2026-11-21, S2-23)
- A new family took one clock model (70 lines, modelled on the G0 one) and a dozen generator lines; every other
  block was a Renode model already used by another family. Check which IP versions a family shares before writing
  models.
- Reset-flag semantics differ per family: L4 has no POR flag and sets BORRSTF at power-on. The watchdog scenario's
  first line ("after power-on") caught it; scenarios that check a reset reason are worth running on every family.
- `pio run` does not rebuild a library when only a header changed: delete the env's build folder after editing
  a header-only part of Verino before trusting a scenario result.

## Channel DMA (2026-11-21, S2-24)
- Reading the request from the register block CPAR points at made one DMA model serve three families and both
  request routers (DMAMUX, CSELR): routing is the firmware's business, readiness is the peripheral's.
- A passing scenario does not show which path ran: Verino falls back to polled SPI and interrupt-driven UART
  receive when no DMA channel is free. Taking the DMA model out of the platform and seeing the scenario fail is
  the cheap proof that the DMA path is the one under test.

## Renaming the project (2026-11-27)
- A blanket rename also changes pictures: the OLED spike drew "Hello Tezgah", so its golden `sha256` changed with
  the word. After a rename, run every scenario once; a `sha256` failure there means regenerate the hash from the
  report, not a bug.
- QEMU device and chardev names carry the project name (`simora-clock`, `simora-gpio`...). Rename the patched
  tree in step with the patch file and rebuild (incremental, ~20 s); `qemu-build.sh` detects an applied patch by
  `simora_clock` in `hw/misc/meson.build`, so an old tree built with the `tezgah` patch must be renamed or re-cloned.

## Flash controller (2026-11-27, S2-25)
- Renode's flash memory starts as zeros and accepts any write, so a settings test passes with erase taken out of the
  model (it did: the first stress run could not tell). An explicit check that programs a unit, erases the area and
  reads 0xFFFFFFFF back is what proves the erase is wired; keep one in every spike that needs the controller.
- That check also found a real firmware bug on L4: `FLASH_BANK2_BASE` is not defined for the L476 headers, so the
  bank-2 branch compiled away and the page index was taken in bank 1. The dual-bank test is now the flash size.
- A scenario step that follows another on the same UART needs `new: false` when the lines arrive together.

## STM32G4 from rules (2026-12-23, 6/06a)

- The G4 is the L4 with the G0's DMAMUX and RTC v3. The RCC map is the L4's for every register the HAL waits on; only the reset
  values differ (HSI16 on and selected, no MSI): `g4: true` on `SimoraStm32L4Rcc`.
- The ADC looks the same and is not: CFGR.EXTSEL starts at bit 5 (L4: 6) and ALIGN is bit 15 (L4: 5). Polled conversions
  passed with the L4 layout; AnalogStream printed nothing, because the model saw no trigger timer.
- The STM32C0's RTC has no wake-up timer: alarm A with MASKSS = 15 and PREDIV_S = 999 gives 1 ms steps. No backup domain either (RCC CSR1 and CSR2, no DBP).
- The F767's flash (one bank) has sectors of 32, 128 and 256 KB; Renode's F4 controller would erase the F4's sector of that number (Stm32Flash.cs `f7`).
- Renode writes a segment's zeros (.bss) at its load address too: with NXP's flash script that is where the code for the ITCM lies. `flash_image()` in renode.py strips them.
- A PWM that stops in the last two periods of a slice looks alive at its end, and no later edge tells: the page's motor turned on for good (3 of 100 stops, 1 kHz, 50 ms slices). `_silent_pwms()` looks again in the next slices.
- A model that looks at a register now and then caps a rate without a word: the STM32 DMAs looked at the ADC every 50 us, so each stream gave 20000 samples/s
  at most, whatever the firmware asked. The only stream test asked for exactly 20 kHz; its twin with 25 kHz found it. The ADC tells the DMA now.
- stm32-data lists the G474's memory twice, one bank first. Parts leave the factory with DBANK = 1, so the import takes the
  two-bank layout; with one bank a page erase in bank 2 cleared bank 1 and nothing complained (settings-stress found it).
- G474 pins: I2C1 has no SCL on PB6; PA4 to PA7 are on ADC2, so A2 of the Nucleo is no analog input.
  Verino's pin solver offered PA4 all the same until 6/07: a checklist with three analog inputs (ntc-stick) found it, examples with one did not.

## Chip setup checks (2026-12-23, 8/01 to 8/05)

- Renode's I2C and SPI units work whatever the pins and the RCC enable bits say: on six STM32 lines a sensor answered with SCL
  as an input and with the unit's clock off (spikes/chip-setup). ChipSetup.cs asks the registers before a transfer.
- An included .cs that comes from the compiler cache is loaded only when a platform names one of its types. A static helper class
  was found on the first run and missing on the second; as a registered peripheral it is always there.
- Renode's STM32F1AFIO drops the remap bits of I2C1, SPI1 and the USARTs. Stm32F1Afio.cs in front of it keeps AFIO_MAPR.
- Renode's IOMUXC on the RT1064 is a script whose value flips at every read, and the CCM gates are tags: ImxrtRegs.cs keeps both.
  With the check on, every I2C and SPI scenario of the RT1064 failed until Verino routed its pads.
- nRF52840 (8/03): the models already failed a unit that was off or had no PSEL pin, but only as a line in the engine log. What got
  through was SPIM with SCK's GPIO direction left as input, which the specification forbids; the report now names all three.
- STM32 clocks (8/04): `SystemBus.SetPeripheralEnabled` locks a unit as a clear enable bit does, and it survives Save and Load. Renode's UARTs
  drop their `CharReceived` listeners on Load, so a model that listens subscribes again in a `[PostDeserialization]` method.
- Measured on six lines before 8/04: a GPIO write without the port's clock, an ADC pin that is not analog and a console without its TX pin
  all passed. PWM was right already: Renode routes a timer channel by the pin's alternate function.
- "This snapshot is incompatible" at Load: two Renodes compiled the same new .cs at once (6 of 9 runs, 3 in parallel). Each keeps its own
  assembly, the compiler cache keeps one, and the other's snapshot names a missing assembly. Renode reads the cache's list at its
  start, so a lock around `include` changed nothing. `compile_models` fills the cache first (scenarios.sh calls it; 21 s cold, 4 s warm).
- SocketSPI took a lock on its connection, which is null after Load until the first byte: a chip select ended the simulation.
- ESP32, S3, C3 (8/05): I2C and SPI worked with SCL, SDA, SCK or MOSI on no pin, and GPIO34 could be driven. Patch 0012 asks the GPIO matrix and
  IO_MUX (`esp32_gpio_lacks`). IO_MUX registers are in no order on the ESP32 (table), linear on the S3 and C3; the C3's matrix fields are narrower
  than the S3's (input 5 bits, enable bit 6, output 8 bits).
- The first hardware chip select of HSPI found two old bugs: CS0 is signal 11, not 15, and the unit's CS never idled high, so the bus server
  (which ignores a select before the first high) lost the first transaction.
- Steps that expect several lines printed in the same millisecond need `new: false`: the first step takes the whole batch.

## Rare failures and the F767 (2026-12-23, 8/06)

- A scenario that fails once in 50: run it 48 times, 8 at a time, each with its own `--out`, and compare the failed report with a good one.
- net_time (1 in 48): ESP-IDF's SNTP client waits 0 to 5 s at random before its first query. Near 0 its line lands in the same 0.1 s slice as
  the line before, and `expect` wants a new line. A line that may come with the one before it needs `new: false`.
- gpio-dht on the S3 (9 of 1000 reads): the driver's fault. `set_mode()` took 81 us to release the line, then a tick interrupt could come before
  interrupts went off: 155 us, and the response low ends at 110 us. A chip can do the same. Release an open-drain pin after `NoIrq`, as DS18B20 does.
  The first guess (QEMU's 100 us slices of the other core) was wrong: a probe that logged each pulse width showed it at once.
- F767, two faults that no scenario had met: Renode's stm32f746.repl names the timer pins twice and the second connection drops EXTI
  (`keep_exti`; the G0 had the same), and Stm32F4Dma.cs did not know the F7's USART registers, so a DMA receive ring stayed empty.
- `models_ready` compiles the C# models once per Renode and model set, before a server's first session; others wait at a file lock.

## i.MX RT1064 ADC (2026-12-23, 6/06c)

- Renode 1.17's IMXRT_ADC writes a result to the data register numbered like the channel, not like the trigger. Software reads are
  right on channel 0 only; channels 8 to 15 end the simulation (index out of range). ImxrtAdc.cs replaces both units.
- The first scenarios used channel 0, so they passed. Test a peripheral with several channels on more than the first one.
- A pad table copied from another project was right, but only NXP's own pin data (hal_nxp) could say so: compare in a test.

## STM32C0 from rules (2026-12-23, 6/06b)

- The C071 is the G0 without a PLL: the same EXTI, DMAMUX, GPIO and ADC registers. CSR1 and CSR2 sit where the G0 has BDCR and CSR.
- It starts at HSI48 / 4: the firmware must raise the flash latency before it changes HSIDIV, because the core runs from HSI.
- ADC: VREFINT is channel 10 and the temperature sensor 9, in the middle of the pins' numbers; inputs go up to 22.
- The RTC has no wake-up timer, so the platform leaves it out: a model would let firmware use a timer the chip does not have.

## L4 sleep (2026-11-27, S2-26)
- The L4 RTC has the F4 register layout, so Renode's `STM32F4_RTC` serves it unchanged; only the EXTI lines differ
  (alarm 18, wake-up 20). Check a register map before writing a model: the PWR model was the only new piece.
- Renode ships one STM32 RTC model. G0 (RTC v3: ICSR, SR, SCR) and F1 (counter RTC, alarm only) each need their own.
- STOP is only a WFI in the simulator, so the clock restore after it is checked by reading the RM, not by a scenario.

## G0 sleep (2026-11-27, S2-27)
- Renode's `LimitTimer` keeps its value when `Limit` changes: call `ResetValue()` after setting a new limit, or the first run
  uses the old count (the first sleep ended after 0 ms). Setting `Value` above the old limit throws.
- Renode's `Frequency` is `ulong` and the ternary of `uint` and `long` does not compile: cast both sides.
- The G0 RTC wake-up is a direct EXTI line (19): no rising-edge register, the mask alone arms it.

## F1 sleep (2026-11-27, S2-28)
- The F1 PWR registers (CR.PDDS/CWUF/CSBF, CSR.WUF/SBF/EWUP) are the F4 ones: the F4 model needed only a switch to leave the RTC flag hook off
  (`rtcIsr: -1`), because the new RTC keeps its own state over the machine reset.
- The F1 RTC has no sub-second or wake-up timer. Verino sets PRL to 39 (LSI 40 kHz) so the counter counts ms and the alarm is a 1 ms resolution timer.

## F1 and L4 ADC (2026-11-27, S2-29)
- The F1 ADC registers match the F4 ones except for the control bits (SWSTART 22, CAL/RSTCAL), and L4's ADC is a different block (ISR/CR/CFGR/SQR1,
  ADEN/ADRDY handshake, ADCAL self-clears): one model, two layouts, kept apart by a constructor argument.
- The first F1 run read 1635 mV for 1.65 V: Verino assumes 1.20 V for VREFINT on F1 (no factory reading), so the model must use 1.20 V, not 1.21 V.
- L4's factory VREFINT_CAL is measured at VDDA = 3.0 V: the model's reading is 1.21 / 3.0 * 4095, not / 3.3 as on F4.


## G0 ADC (2026-11-27, S2-30)
- Renode's G0 ADC accepted the HAL's writes but returned 0 for the sampling-time register, so HAL_ADC_Init failed and the app died with "Core start failed"
  and no other message. `SIMORA_RENODE_NOISY=adc1` showed the last access (the read-back). When a model keeps only some bits, write one that keeps them all.
- G0 HAL puts the ADC in CHSELRMOD sequencer mode: CHSELR is a list of nibbles (0xF ends it), not a bit per channel; the first conversion channel is the low nibble.

## S3 RMT (2026-11-27, S2-31)
- The S3 RMT has the same item format as the ESP32 but a different register map: TX CONF0 at 0x20+4n (CONF_UPDATE bit 24 and TX_START bit 0 are write-only actions), INT at 0x70..0x7c with TX_END 0-3, ERR 4-7, TX_THR_EVENT 8-11, TX_LIM at 0xa0+4n, SYS_CONF 0xc0 for the source clock, RAM at +0x800 (48 words per channel), GPIO matrix signals 81+ch.
- `esp32s3_soc_add_unimp_device` became unused once RMT was the last caller; it carries G_GNUC_UNUSED instead of being deleted so the next unimplemented block can use it.

## S3 ADC (2026-11-27, S2-32)
- IDF 6 one-shot on the S3 only needs SENS: EN_PAD (bit 19..30 of MEAS1/2_CTRL2) picks the channel, ATTEN1/2 two bits per channel, DONE bit 16, data in [15:0]. Until patch 0036 the eFuse had no calibration and Verino's read_mv() used 0..3100 mV, so 1.65 V gave 2179 raw.
- After changing `INCLUDE_DIRS` in a component CMakeLists, ninja does not rebuild objects that picked the old header from the include path; delete the object (`.pio/build/<env>/src/app.cpp.o`) or the first build keeps the old pins.
- The runner opens the GPIO channel for any scenario with `analog:` steps now, not only `drive:`.

## GPS service (2026-11-27, S2-33)
- A module that talks on its own needs a time hook: the runner calls `tick(vt)` of the GPS service after every slice, and sentences go out when their virtual time has passed, so a firmware's `read_line` sees whole lines on its own schedule.
- A command the firmware sends at start-up is logged before the scenario's first expectation finishes; check it with `new: false`.

- Renode's `UART.STM32_UART` takes its baud rate from BRR and `frequency`, 8 MHz unless set: 9600 baud at a 100 MHz bus
  became 767 baud and each fix came later than the last (it looked like delivery by host time; it was not).
  `uart_clock()` sets it from `uart_hz` or `systick_hz`; `checks/gps_pace.py` fails when it is wrong (2026-12-22: F411RE,
  F401RE, F446RE and BlackPill print every fix within 300 ms of its second, also on a loaded machine).

## PCNT and the GPIO input matrix (2026-11-27, S2-34)
- The ESP32 routes a peripheral input through `GPIO_FUNCx_IN_SEL_CFG` (0x130 + 4 x signal): bits 5:0 pin, 0x30 constant low, 0x38 constant high, bit 6 invert. PCNT signals are 39 + 4 x unit + channel (pulse input) and 41 + 4 x unit + channel (control input). Every input starts on constant low, or an unconfigured unit would count pin 0.
- Scripted pin edges run ahead of the expectations: the runner hands them to QEMU with their time, so a log line they cause can appear before the next `expect` starts. Use `new: false` for it, and start the scripted edges after the app's first report.
- Renode's STM32 timer ignores slave mode (external clock, encoder): a timer meant to count TI1 edges counted 55718 per second on its own clock.

## DAC (2026-11-27, S2-35)
- The ESP32 DAC is two RTC_IO registers (0x84, 0x88): the one-shot driver writes the code into bits [26:19] and sets XPD_DAC; the pad is 0..VDD3P3 (3.3 V assumed). The RTC_IO block lives in the RTC_CNTL model, so the hook sits there.
- A DAC output is a level, not an edge: `expect: dac` also counts the value held when the step began, so a min/max window over a sine needs a step of at least one period.

## ADC trigger and DMA (2026-11-27, S2-36)
- A peripheral that the DMA reads with PSIZE = 16 bit needs `IWordPeripheral`; without it Renode logs "Word read isn't supported", returns 0 and never clears EOC, so the stream stalls and the log floods (a 0.1 s run took over two minutes).
- Do not poll a timer from a model every few microseconds: Renode slows to a crawl. Look every 1 ms while idle, then take one event per period (the timer rate read once from PSC and ARR).
- The generated platform (`stm32gen.py`) and the hand F4 platform (`renode.py`) both create the ADC; a property like `TimerHz` has to be set in both.

## PCNT glitch filter (2026-11-27, S2-40)
- The reset value of PCNT CONF0 already has the filter on (16 cycles); a model that counts every edge differs from the chip only for pulses shorter than the filter, so a scenario needs sub-microsecond `at:` times (e.g. `3.5000002s`) to see it.

## Device models with 16-bit registers (2026-11-27, S2-41)
- Renode's bridge reads a block, QEMU's bridge one byte at a time: a model that returns the register's two bytes per call returned the high byte twice on QEMU. Keep a byte index that runs on until the next write.

## Subclassing Renode peripherals (2026-11-27, S2-43)
- The stock `STM32_Timer` has public `OnGPIO`, `ReadDoubleWord` and `WriteDoubleWord`, but reflection's `IsVirtual` is true only because they implement interfaces: they are sealed in practice. A subclass hides them with `new` and lists the interfaces again (`IGPIOReceiver`, `IDoubleWordPeripheral`); the bus and the platform loader dispatch through the interfaces, so the subclass is called.
- Slave modes need the internal clock off: `Enabled = false` after every write of CR1, SMCR or EGR when CEN is set and SMS counts the pins. Without it the timer free-ran (38 000 counts a second in a pulse counter).
- Trigger select values (RM0383 SMCR.TS): 4 = TI1F_ED, 5 = TI1FP1, 6 = TI2FP2, 7 = ETRF. HAL's `TIM_TS_TI1F_ED` is 0x04 << 4, not 5.
- To read the shape of a Renode class without its source: run `renode --disable-gui -e 'i @script.py'` with an IronPython script that writes to a file (`print` goes to the monitor, not to stdout), and look at `GetMethods`, `GetFields`, `GetConstructors` of the type.

## LEDC models (Simora, Dec 2026)

- **A duty write restarted the period.** Verino's `analog` example writes the servo duty every 50 ms; the
  models started a new period at each write, so the ESP32-C3 servo showed pulses every 10 to 20 ms and the
  scenario measured 100 Hz instead of 50. The chip's counter runs on and takes a new duty at the next period
  start; the ESP32 and S3/C3 models now do the same.
- **A clock bit was ignored.** The ESP32 model always counted the 80 MHz APB clock; ESP-IDF puts a 50 Hz
  timer on REF_TICK (1 MHz, `tick_sel` = 0), so the ESP32 servo ran at 4 kHz. No scenario checked that pin.
  → Every PWM output an example drives gets an expectation in each board's scenario, not only the first one.

## I/O expanders on the workbench (2026-12-04, S3-10a)
- A model line (INT) changed inside a bus transfer first reached the MCU pin at the next slice (50 ms live):
  a firmware that counts INT edges on a PCA9555 counted one press nine times. Driving the pin from the bridge
  thread would need the engine's main loop, which the transfer holds; instead the change rides on the bridge's
  answer (" L <pin> <level>") and the engine applies it inside the transfer (QEMU patch 0008, Renode
  SocketI2C/SocketSPI ApplyLines). One press now counts once on both engines (S3-10e).
- Parts on expander pins have no board pin: anything that looks a part up by `pin` (eval `on()`, the page's
  hello, the wiring list) needs the `via` case.

## I2C memories: an address refused, a long write (2026-12-23, phase-6/04a)
- Renode's `STM32F7_I2C` (G0, L4, F7) and Simora's own LPI2C never asked the device whether it takes its address, so
  acknowledge polling ended at once and an early SHT4x read got data. The class is sealed: engines/Stm32I2cV2.cs
  replaces it. ST's HAL writes TXDR before START (keep the byte), and `I2C_WaitOnSTOPFlagUntilTimeout` takes
  STOPF seen before NACKF for success: STOPF may only show at the next read of ISR, as the STOP follows the NACK.
- QEMU's bridge cut a write after 64 bytes (patch 0011). No display or sensor model minded; an EEPROM page did.
- A device with its own memory must not lose it in `reset()`: engines send RESET when the board restarts.

## esp-emulator 1.6.0 (ESP32-C6, 2026-12-23, phase-6/03a)
- It accepts a registration only while the machine runs: with `--gdb-halt`, send Register first, then detach the debugger
  (`$D#44`), then read the RegisterAck. Waiting for the ack first hangs.
- TimeGrant carries on across a chip reset, SimTime starts again at 0: at TimeWaiting the board's time is the sum of the
  grants. Scheduled GpioDrives are dropped by a reset, so the adapter sends them slice by slice.
- An undriven pin reads high, so the firmware's first "chip select high" is no message: select state starts at 1.
- A chip select driven as GPIO needs the clock pad in the SpiClaim. A write (rx_len 0) wants no answer; a write and the
  read after it are two requests. `pin_levels` in the transfer is the truth for chip select and D/C.
- A read of 32 bytes or more arrives in pieces (`continues`); nothing marks the last one, so STOP is told late.
- The program updates itself in the background unless its settings file says `{"autoupdate": false}`.
- Host time runs while an edge crosses the socket, so an answer due within microseconds must come from a part module
  (`--cosim-board`, WebAssembly, no imports): engines/esp-part/pins.c. Measured from the firmware's write to the read
  that sees the answer (1200 edges, 160 MHz): 2.1 us at best, 2.7 us on average, 6.9 us at worst.
- A chip select the SPI controller drives itself (`spics_io_num` = pin, the W5500 driver) goes low once when the driver
  takes the pad and `pin_levels` keeps showing it low: no edge frames a transfer. The adapter takes a pin whose only edge
  is 5 us or older at the first transfer as the controller's and frames every transfer itself (`CS_STANDS`); a GPIO falls just before its transfer.
  Judged once per fall: the bound was 30 us at every transfer, and ESP-IDF on the C6 sent its first three commands within 27 us (31/02b).
  A pin that was the controller's stays so until a reset: a device removed and added again shows it high for 190 us only. The time alone does not tell them apart:
  Verino's GPIO selects fall 13 us before. ESP-IDF gives devices with a chip select of the controller the slots from 0 up, the others from 5 down (`try_acquire_free_dev`).
  A driver that is removed and installed again shows one long high time in between: judged anew then, unless the transfer's
  `cs_slot` is 5, which this emulator reports when the controller has no chip select enabled.
- A part's own drive does not come back as an edge of the pin it watches while the chip releases it (DHT, DS18B20).
- `part NAME input` words may hold commas, not spaces; `part NAME state` prints the PartState values as `name=value`.

## SPI parts that are polled (2026-12-23, phase-6/04b)
- Every chip-select cycle is a round trip to the Python model (0.1 to 0.3 ms of wall time), so a driver that polls a
  status register without a pause slows a live session down: the BlackPill with an MFRC522 ran at 0.09 of real time.
  100 us between polls (fair to the bus on a board too) brought it to about 0.5.
- XPT2046 (phase-6/04c): PENIRQ also goes low during every X, Y and Z measurement, touched or not (data sheet, PENIRQ
  Output), so firmware with an edge interrupt on it sees its own reads. A click in the page can start and end inside one
  slice of device time: the page holds the pen for 0.1 s of it.
- A UID in YAML needs quotes: `04112233` is an octal number. `simora check` refuses anything but text.

## nRF52840 on Renode (6/05b)
- A machine reset makes Renode's GPIO ports forget the levels driven from outside: a pin held high reads as open, and the
  next drive to low is no edge (the port thinks it is low already). NrfPower.cs keeps them (`Leaving`, `Restore` in the reset
  macro). The STM32 ports were not checked for this.
- The monitor's `macro` takes several commands in one string, separated by `;`.
- Firmware that polls a register for tens of milliseconds costs 10 to 20 s of host time (the 85 ms page erase). The chip
  halts the CPU there: halting it in the model is right and fast.
- When a probe's line fails, the scenario stops driving pins, so later lines fail too: look at the first gap only.
- Pin parts and nRF52840: Renode's GPIO port tells a listener nothing when a pin turns to input; the part module must watch
  DIR, DIRSET, DIRCLR and PIN_CNF. Without it the analog multiplexer reads its select lines as 0 and always gives channel 0.
- The live session sends a fast PWM as one duty per slice. A PWM that stopped inside a slice left its last duty standing
  (a fan ran on at 60 % after duty 0): `pwm_ended` (livesignal.py) now closes it. This was so on every Renode board.
- Renode's ports report level 0 for every watched pin at the start, before the firmware does anything: active-low LEDs looked
  lit. `Renode.driven` asks the port registers which pins are outputs; until then the live session holds these pins back.
- A wait loop that reads a timer peripheral on every pass is dear in Renode: i2c-air (15,000 transfers in 10.6 s of device time)
  took 140 s on the nRF52840 against 13 s on the L476, whose HAL reads a tick in RAM. With the timer read every 32nd pass: 51 s.

## What small examples on every board found (2026-12-24, 9/04)

- Six examples of 25 lines on all 22 boards found four gaps that 568 scenario pairs had not: they cross every board with every kind of pin.
- ESP32-S3: pins.py knew GPIO0..39 only, so GPIO40..48 could not be driven; the live session logged an error and the input stayed low.
  QEMU's patch had all 49 pins. `fits()` keeps GPIO40 and higher off the other chips.
- F767: no ADC model, so every `read_raw()` ran into the HAL's timeout and the session fell 25 s behind. The F7's ADC is the F4's (RM0410 ch. 15);
  VREFINT_CAL sits at 0x1FF0F44A. `family_of("simora:stm32f767.repl")` was None because of the prefix.
- F103: Renode's AFIO passes pin changes to EXTI but not the level a pin has when EXTICR selects it: a button released (high) before the firmware set
  it up lost its first press. Stm32F1Afio.cs sets the line at the EXTICR write. PA pins never showed it (port A is selected at reset).

## What a run of every pin found (2026-12-24, 10/01)

- `checks/pin_matrix.py` runs every pin the workbench offers on 22 boards (1,667 pins and roles). 28 failed, for five reasons; all are fixed.
- STM32 boards of the workbench had no `timer_hz`: the timers ran at the platform's 10 MHz, PWM 5 to 17 times too slow. Scenario files give the
  clock themselves, so none showed it. An APB prescaler of 4 needs `timer_hz_apb2` too (F446, F767).
- RT1064: Renode's IMXRT_GPIO has one interrupt output, the chip two (pins 0..15 and 16..31). Wired to both NVIC lines, a pin of one half also ran
  the other half's handler, which finds nothing to clear: the firmware hung. ImxrtGpio.cs splits it.
- G071 and C071: the ADC's sequencer has two modes. With CHSELRMOD = 1 a rank has 4 bits, so channels 15 and above cannot be named: Verino's PB12
  (IN16) read PA0. That was a bug in Verino, not in the model; the model now treats 15 as "end of sequence".
- ESP32: with an empty ADC_VREF eFuse ESP-IDF refuses to calibrate. The field is sign and magnitude, so 1100 mV exactly is 0x10 (minus zero).
  The ADC's curve is the inverse of ESP-IDF's line fitting; at 12 dB 0 V reads 142 mV and 3.3 V reads code 4095.

## What the evaluation tasks on other boards found (2026-12-24, 10/02)

- The tasks' reference apps name pins as pins::NAME, so `checks/task_matrix.py` runs them on any board with their own checks. No scenario had
  crossed the parts with the boards.
- Renode's STM32_Timer changes a PWM output at the compare match and at the update only. A CCR written below the counter while the output is
  high left it high, with a CCR of 0 for good: a motor told to stop ran at full speed, depending on the moment. Stm32Timer.cs compares at the write.
- Renode's IMXRT_GPIO sets, clears or toggles all 32 pins on a write to DR_SET, DR_CLEAR or DR_TOGGLE (its callbacks ignore the written bit).
  Single LEDs never showed it; two motor direction pins did. ImxrtGpio.cs does it by bit, and pin_matrix checks that each output is high alone.
- Renode can make a fan's tachometer: a free-running square wave in PinParts.cs (`Square`) that follows the speed.
- Only 11 boards had pins for RS-485 and the modem, those with an example in Verino. The others now get them from Verino's pin solver.
- Single-wire parts (DHT, DS18B20, HX711, keypad, 74HC165, TM1637, analog multiplexer) had never run on the RT1064. The chip has no open drain on
  a GPIO: a line is released by turning the pin to an input, which Renode's port hands on as low. PinParts.cs follows GDIR, ImxrtGpio.cs shows a
  released line as high.
- With interrupts off a wrapped SysTick is only pending. Verino's micros() on the RT fell back by 1 ms then; the STM32 side already counted it.
- On the nRF52840 an open-drain line is released by direction too: the watcher takes a TM1637's lines from PinParts.cs there.
- The first PlatformIO build of a chip installs its packages; three such builds at once on a new machine broke each other (Actions, and any new
  user with two sessions). BuildPool runs them one at a time until the first has succeeded.
- "Renode closed the monitor connection" at random: two Renodes stored the same newly compiled model at once and one ended with "being used by
  another process". Every start compiles the models first, under a lock (`models_ready`); a Renode that ends now tells its exception, taken
  from /tmp/renode-<pid>-crash.
- esp-emulator reports the last edges of a slice with the next one, and the pin's level where the grant ended: a 25 kHz PWM looked ended or had a
  false period, so a fan's motor ran up. The level is dropped for pins that toggle in runs, and the next slice decides whether a PWM ended.
- A Verino example that has a board but not that pin (RS-485 on the ESP32-S3): the solver picks it, as on the boards without an example.
- An app that must stop a motor at a knob's end needs a margin on the first ESP32: its ADC reads 142 mV at 0 V (the evaluation's own reference
  app crept on at 9 rpm after the ADC curve was modelled).
- Renode's NVIC keeps SLEEPDEEP over a reset, so after the first STANDBY every WFI stopped SysTick and `vr::delay_ms` hung: a firmware that
  sleeps twice shows it, one sleep does not. The PWR models clear it in Reset() (docs/upstream/renode-nvic-sleepdeep-reset.md).
- A PWM duty of 100 % (CCR = ARR + 1) dropped for 40 us each millisecond on some boards: Renode counts to the match with a second timer, which
  reached it now and then as the period ended. Stm32Timer.cs gives it the largest value for a CCR above ARR.
- Two pins that can carry the same timer channel (PA0, PA5 and PA15 for TIM2_CH1) are ORed by Renode: a pull-up on one hid the other. Pins now reach
  the timer by number and only the one in alternate function mode counts.
- A wait in board time must not end on real time: the first Renode of a computer compiles models for a minute, and a button was pressed before
  the firmware had started ("0 interrupts for 1 presses", Actions only). `Bench.wait_vt` gives up only when the time stands still.
- Renode's PPI holds tasks back to the next synchronisation and its nRF TIMER has no SHORTS: a stream sampled through both ran wrong. NrfCount.cs has
  both, and the QDEC. The specification's table counts up when B leads, so Verino swaps PSEL.A and PSEL.B to count like the other chips.

## STM32H743 on Renode (2026-12-24, 13/01 to 13/04)
- Renode's stm32h7.repl has SPI4 only, an RCC that drops the enable bits of units it has no model for (SPI1EN reads 0), a PWR of fixed values and
  external memories up to 0xDFFFFFFF, where Simora's helpers sit. `platform_copy()` replaces or removes them.
- A unit registered twice (`sysbus ...; rcc RegistrationPeripheralAlias.X`) needs Renode's own RCC: the alias goes when the RCC does.
- ST's HAL sets no PCSEL bit for the ADC's internal channels: a model that demands one makes VREFINT read 0.
- `__HAL_PWR_VOLTAGESCALING_CONFIG` also writes SYSCFG_PWRCR: lost while SYSCFG has no clock (the clock gate showed it).
- Two connections of one GPIO pin in a description: the second replaces the first, so WKUP1 goes into the line that is there (`pwr@0`).

## A SysTick time base with interrupts off (2026-12-29, phase-35/04)
- ICSR's pending bit counts one missed tick, no more. Code that keeps interrupts off longer (a DHT frame: 5 ms) sees `micros()` fall back by 1 ms at the second wrap, and a timeout in unsigned
  arithmetic fires at once. Verino counts the wraps between two looks at SysTick->VAL (stm32_common.cpp; mcuxpresso.cpp since 310b38b); a free-running timer (nRF52840) has no such trap.

## FreeRTOS on Renode (2026-12-24, 14/01 and 14/02)
- The kernel writes 0xFF to the first interrupt priority and counts the bits that stay: a platform without `priorityMask` stops it (nrf52840.repl).
- `vPortSetupTimerInterrupt` is weak: an empty one keeps the backend's tick, so `micros()` does not jump when the scheduler starts.
- A critical section before the scheduler runs leaves interrupts off (uxCriticalNesting starts at 0xaaaaaaaa): objects begin inside the app's task.
- After STOP `xTaskCatchUpTicks()` moves the kernel's time on; without it tasks sleep the STOP time again.

## Build times of the ESP boards (2026-12-24, 15/02)
- ESP-IDF's `MINIMAL_BUILD` with only the components that Verino needs takes 974 files instead of 1079 (C3) and no measurable time off, and an app could
  no longer include the rest: not used. Wi-Fi, lwIP and mbedTLS come in through each other.
- ESP-IDF reads `SDKCONFIG_DEFAULTS` only while there is no `sdkconfig.<env>`: `sync()` removes the generated file when the defaults change.
- Two first builds of one board side by side compile the framework twice at half the speed; the second one waits for the first (`_slot`).

## What unplugging every part found (2026-12-24, 16/03)
- A register that nothing has written yet looks like a value: 80000h compensates to 26 C on a BME280, an accelerometer reads 0 mg, a BH1750 0 lx.
  A driver needs to know whether a sample exists; a delay after begin() hides it until the part loses its power.
- SPI has no acknowledge: use what the part always sends (the MCP3008's null bit, the MAX31855's zero bits, a configuration register).
- `millis() - start >= t` is up to 1 ms early, because `start` was cut to a whole tick. Use `>`.
- Two models were too kind: LIS3DH and LIS2DW12 measured in power-down, the SCD4x answered a read without data. docs/driver-faults.md has every driver.

## Power cuts and restarts (2026-12-24, 16/04)
- A power cut is a new engine with the old flash: Renode's flash regions through FlashKeep.cs, QEMU's image file (it writes through), esp-emulator's
  `--save-state` (written when it gets SIGINT). RAM, registers and reset flags are then truly from power-up, with no list of what to clear.
- The new engine counts from 0: the runner adds `t0`, the bridges `start_s`. Without it a part's `now` stood still and a 24LC256 stayed busy for good.
- Renode resets every peripheral when the firmware restarts the chip, and the bridges passed that on: the parts' models lost their registers. A part
  has its own power; the bridges now only end the transfer.

## A held I2C line on Renode (2026-12-24, phase 18/01a)
- Renode's GPIO ports read an output pin back as it was written, open drain or not. A firmware that looks whether SDA is really high then sees a free
  bus on a held one: I2cHold.cs clears the bit in IDR after each read.
- STM32: BUSY rises with SDA low and stays until a STOP or PE = 0. HAL waits 25 ms for it and then only returns HAL_BUSY, for ever.
- PlatformIO keeps `verino.pio-link` with the path of the worktree that built the native tests first (~/.cache/verino/tests-native): in another worktree set
  PLATFORMIO_LIBDEPS_DIR and PLATFORMIO_BUILD_DIR, or it tests the other copy.

## RAM and the clock at power-up on Renode (2026-12-24, phase 19)
- RAM is zero in a new machine: an app that trusts a variable nobody set looks right. RamFill.cs fills it before LoadELF.
- Renode's LoadELF writes zeros for a segment without bytes in the file, also in the reset macro. STM32duino's `.noinit` and heap/stack segment has its
  load address in RAM, so the RAM pattern and `.noinit` were lost: `without_ram_zeros` (renode.py) loads a copy without such segments.
- Orphan sections (`.noinit`) land where the linker likes; Verino's nRF52840 start-up clears `.noinit` after power-up on purpose (VR_KEEP).
- A counter written by a CPU hook on main() is safe: no wait is running yet. Written in the middle of a run it ends the waits that are.
- Host ports from bind(0) lie in the range of outgoing connections: another program can take one before the engine opens it (runutil.py `free_port`).
- `recv(n, MSG_WAITALL)` on a Python socket with a timeout returns what is there: under load a message of esp-emulator came in two pieces and the
  adapter took it for a closed socket (1 of 80 runs with 20 at a time). Read in a loop. A run that ends in "error" once is a bug to find, not bad luck.

## ESP32 family: clock and RAM at power-up (2026-12-25, phase 20)
- esp_timer: systimer UNIT0 on the C3 and S3, the LACT of timer group 0 or 1 on the ESP32 (set to 0 by ESP-IDF at start-up). Patch 0015 gives them a start value.
- Espressif's QEMU kept the systimer counters through a restart of the chip, so millis() went on; on the chip it begins at 0 (patch 0015, spikes/cold-start).
- RAM filled when the machine is made (patch 0016): ROM, bootloader and ESP-IDF start as before; `__NOINIT_ATTR` data keeps its content over esp_restart().
- "no firmware" for a whole spike after VERINO_DIR changed: .pio/libdeps/*/*.pio-link pointed to a folder that was gone, and PlatformIO crashed on it.
  checks/verino_examples.py removes such links now; the earlier belief that PlatformIO "fails once" was wrong.

## PlatformIO's second platform version (2026-12-25, phase-21/03)
- Installing a second version of `espressif32` gives the newer packages the plain folder names (`framework-espidf`) and renames the older ones.
  CMake has the old path in every built project, so the next build stops with "Multiple ways to build the same target" or a missing
  `esp_newlib.h`. All projects of a machine use one version (Verino change note 0032); after a move delete `.pio` and `sdkconfig.<env>`.

## esp-emulator: the ESP32-C5 and CAN (2026-12-25, phase-21/03)
- The C5's boot loader is at 0x2000 (`CHIP_OFFSETS`), its flash 4 MB in PlatformIO's board file; a merged image of another size breaks the power cut.
- A GpioLevel message can lie inside the time of a run of GpioEdges that comes after it (WS2812 on RMT): the run is the truth, the level goes.
- CAN: a TwaiClaim names both pads (`buses: {can0: {tx, rx}}`), TwaiBus tells when the controller is on the bus, TwaiTx is a frame that has ended.
  A TwaiRx sent before the controller is online is lost. The service answers at the next stop, 1 ms apart.

## esp-emulator: Wi-Fi and BLE (2026-12-25, phase-22/01)
- `--net user,net=10.0.2.0/24` gives the gateway 10.0.2.1 (the host's loopback) and the device 10.0.2.2; there is no guestfwd, and any other address
  goes out through host sockets. The program is static, so no preloaded library can redirect it: a namespace does (engines/netns.py).
- A socket belongs to the namespace it was made in, wherever it is used: a small child inside hands sockets out over a unix socket (SCM_RIGHTS), and
  the runner connects them to the emulator's own ports (co-simulation, GDB, control) and to servers on the device.
- `--ble-hci tcp:` connects out and speaks H4 like QEMU's UART, so services/ble.py serves it as it is. It needs `--elf` (it finds the controller's
  functions by name), and `--elf` stops at the first panic unless `--no-panic-intercept`.
- The app's place in the flash comes from the partition table (`app_offset`): with Wi-Fi an OTA app is over 1 MB and wants `partitions_two_ota_large.csv`,
  whose first slot is at 0x20000.

## SPI clock mode (2026-12-25, phase-22/03)
- Engines tell only the mode ("M <0..3>" on the bus's socket); the bridge knows the part and makes the bits late. One rule for ten chips.
- Where the bits are: STM32 CR1 bits 1 and 0 (H7: CFG2 bits 25 and 24), nRF SPIM CONFIG, LPSPI TCR bits 31 and 30, ESP32 PIN bit 29 and USER bit 7,
  S3 and C3 MISC bit 29 and USER bit 9 (CPHA is the exclusive or of the two). Renode's LPSPI gives TCR back without CPOL: a watchpoint on the write.
- esp-emulator holds the chip while a part answers, and its GDB port with it: a register cannot be read during a transfer.
- Transfers with no chip select enabled (cs_slot 5) are never the controller's own select (the S3's flash reads its ID in two of them).

## Two engines for one chip (2026-12-25, phase-22/02)
- `checks/two_engines.py` runs QEMU's spikes of the ESP32, S3 and C3 on esp-emulator: same firmware file, models and steps, bus pads read from the
  source. Equal answers of two independent programs are the best evidence short of a board; a difference points at one of them.

## Lines that change at their time (2026-12-25, phase-22/04)
- A model says when a line will change (`plan_line`); the bus answer carries it ("<pin> <level>+<ns>") and the engine keeps the timer: LimitTimer on the machine's
  clock in Renode, QEMU_CLOCK_VIRTUAL, esp-emulator's own queue. Before that a line that no bus transfer changed came up to 0.1 s late (the runner's slice).
- The runner asked a part for its changed lines once for each wired line and lost the second one: one ask per part (tests/test_lines.py). LIS3DH, MCP23017 and
  every other part with two wired outputs had this fault.
- esp-emulator sends an SPI write on and runs further; only a read waits for the answer. What a write changes at once (BUSY) reaches the pin late.

## LoRa: SX1262 (2026-12-25, phase-22/04)
- BUSY rises up to 600 ns after NSS (DS.SX1261-2, 8.3.1): a driver that reads it at once sees the level from before its command. 1 us of waiting is enough.
- With a TCXO the calibration at power-up fails and leaves XOSC_START_ERR: SetDIO3AsTCXOCtrl, ClearDeviceErrors, then Calibrate again. SetStandby(XOSC) followed by
  GetDeviceErrors shows a wrong setting at begin() instead of at the first packet.

## A polled pulse and the tick interrupt (2026-12-25, phase-22/05)
- gpio-sonar on the ESP32-S3 read 13.0 cm for 12.5 in two full CI runs. A trace of the pin's edges and of the firmware's reads: the sample starts at a FreeRTOS tick, the echo of
  12.5 cm ends 0.965 ms later, and the next tick's interrupt keeps the CPU for 40 to 55 us from just then. `-icount shift=5` runs about 8 times slower than the chip, and so
  does that interrupt. Which side of the edge it fell on changed with the build and the start-up time, so it looked random.
- A scenario for a pulse the firmware polls: a length that ends between two ticks (20 and 155 cm here), or `icount: 3` for the board.
- The length alone was not enough: with 155 cm 2 of 24 runs on the S3 still read 154.8 (an interrupt at the echo's start), with `icount: 3` 0 of 24 (2026-12-26).

## Bus clocks (2026-12-25, phase-23)
- The engines move bytes in no time, so a rate must come from the registers. STM32: SPI needs the APB prescaler (RCC_CFGR) and the scenario's `systick_hz`; I2C v1 has PCLK in
  CR2; TIMINGR counts plus 4 clocks and 100 ns for the edges came within 5 % of 100 kHz on the G0, L4, G4 and F7. H7: SPI1..3 run from PLL1 Q = core clock x P / Q.
- Espressif's QEMU dropped SPI_CLOCK_REG (ESP32) and I2C CLK_CONF (S3, C3): patches 0019 and 0020 keep them.
- What it found at once: Verino's drivers of the PCF8574, the LCD backpack and the SCD4x ran at 400 kHz, their data sheets say 100 kHz. Fixed with `vr::I2c::limit`.
- Two lines that the firmware logs in one slice: a step that waits for the second one starts after both. Leave time between them.

## Flash wear (2026-12-25, phase-24)
- QEMU needs no patch: its trace event `m25p80_flash_erase` goes to qemu.log. Simora's Renode units log each erase; Renode's own F4 and H7 units are watched by
  FlashTell.cs (a hook on writes to CR).
- Renode's F4 flash unit warns about every programmed word. That filled renode.log to its cap, and the cap silences what is counted later: the unit is quiet now.
- `vr::Settings` on STM32, nRF52 and RT1064 erased each area twice in a round (before use and after). Measured 3.98 s between erases where the layout gives 7.4 s.
- From the bytes used up (phase 26/02) against the counted erases, one run each: G071, F103, L476, C071, nRF52840 0.987; F411, F767, H743 and ESP32-C3 1.00. NVS goes round
  in five of its six pages; with six the C3 came out 1.2 too long.
- The original ESP32 runs its flash operations very slowly in QEMU (10 s of wall time for 1 s with a save every 20 ms); the ESP32-C3 is 25 times faster.

## Interrupted updates (2026-12-25, phase-24)
- ESP-IDF's rollback works in both engines: an image that restarts before `esp_ota_mark_app_valid_cancel_rollback` is left for the old one, after a watchdog and after
  a power cut alike. An app that marks itself valid first and hangs then restarts for ever.
- `partitions_two_ota_large.csv` has no factory slot: the first image sits in ota_0 and the update goes to ota_1.
- A device that asks again every few seconds after a failed download erases the same sectors each time: the flash wear note finds that too.

## Power cuts at a flash erase, and slices that end late (2026-12-25, phase-24)
- An erase takes no time on Renode's units, so between two slices the page is always written again. The unit therefore tells flashKeep, which saves the flash at the
  erase itself; the cut then goes on from that file.
- QEMU with `-icount sleep=off`: a stop asked for in a vCPU thread needs the main loop. When the guest went idle meanwhile, time jumped to its next deadline, 5 s away
  (the watchdog's). The stop timer now stays armed 1 us ahead until the VM has stopped (patch 0021).
- After a power cut the new engine's log can be as long as the old one: "same size" is not "nothing new".
- `spikes/*/sdkconfig.*` is ignored by git: a settings file of our own needs its line in .gitignore, or the spike builds only on the machine that made it.

## Console and flash size (2026-12-25, phase-25)
- QEMU's `-chardev file` takes an `input-path`: a FIFO that Simora keeps open for reading and writing is a console that never ends. The output stays an ordinary file.
- ESP-IDF stops in an endless restart when the flash is smaller than the image header says; the hint showed only the last line of the boot.
- Build a new spike once through `scripts/scenarios.sh`, not only by hand: an image that only a twin serves was never built on Actions (checks/verino_examples.py).

## The ticks of the ESP32-S3's two cores (2026-12-25, phase-25/02)
- They came at the same instant: QEMU's SYSTIMER began a period anew when the counter was loaded, ESP-IDF loads it to shift core 1's tick by half a period. A task on core 1 that
  waited one tick slept two about every tenth time, at any `icount`. The ESP32 (ticks from CCOUNT) did not. Patch 0022.
- FreeRTOS wakes a task pinned to core 1 at that core's own tick: a first wait of "one tick" takes up to 15 ms at 100 Hz.
- Finding it: both tick hooks and the task write time stamps to an array, printed later. Compare the ESP32 with the S3 before suspecting the scheduler.

## ADC pins that follow a signal (2026-12-25, phase-25/04)
- One file of doubles (`Signal.save`) serves both engines; each works the value out at the time of the conversion: QEMU patch 0023, AnalogSignal.cs.
- A DMA frame is made at its end: `esp32_gpio_analog_when()` gives each sample its own time. The next frame counts from the last end, not from now.
- Renode does not find a class of another included file once that file came from its compiler cache (CS0246, only from the second start on):
  `model_file()` in renode.py joins the texts instead.
- ESP-IDF's `adc_continuous` divides 5 MHz by a whole number: 51200 asked on the S3 and C3 is 52083 Hz. A firmware that trusts the asked rate reads
  every frequency 1.7 % low. The ESP32, with a fractional divider, gives 51200.
- STM32 on Renode: the conversion rate needs the board's `timer_hz`, else the timer runs at 10 MHz and the stream five to ten times too slow.
- ESP32-C3: `adc_cali_raw_to_voltage` for every sample at 51.2 kHz takes the whole CPU (64-bit divisions); a table of 65 values does not.

## One letter for two commands (2026-12-25, phase-25/06)
- A rename of the signal command's letter to QEMU's GPIO channel also caught the line that sends a DHT's frame: every DHT on QEMU was refused. The step had run the
  scenarios with ADC pins only; the full run found it. tests/test_qemu_commands.py holds the letters against the patches now. A change to engines/qemu.py needs the
  scenarios of every command in it: gpio-dht, gpio-ds18b20, gpio-scale, gpio-sonar, keypads, multiplexers.

## Updates in the workbench (2026-12-25, phase 26/03)
- Which version runs: the bootloader's "Loaded app from partition at offset", then the ELF's SHA-256 in the image there (byte 176); whether it stays: the state in otadata.
  All of it is in QEMU's flash file while it runs. An app's own log line proves nothing after a way back.
- Espressif's QEMU left a CPU interrupt line high when its source was mapped away while it was high: after `esp_restart()` an ESP32 app could crash in
  `esp_timer_impl_init` with PC 0, at every start from then on, and an update "went back" (patch 0024, docs/upstream/espressif-qemu-intmatrix-remap.md).
- A restart of the chip in the middle of work is a test of its own: a power cut starts a new engine and never sees what a software reset leaves behind.
- An I2C bus that goes silent after the network came up on an ESP32-C3: ESP-IDF's `ETH_PHY_DEFAULT_CONFIG` takes GPIO5 as the PHY's reset (SCL of the DevKit). An app
  with its own Ethernet setup sets `reset_gpio_num = -1`. The engine's log says it: "chip setup: i2c0 lacks SCL".
- `vr::delay_ms(100)` in a loop is 110 ms on the ESP32 family (tick 10 ms, never shorter than asked). Exact periods: `vr::Every`.

## Features together (2026-12-26, phase 27/01)
- Every feature was right alone and a 1 kHz `vr::Timer` lost ticks beside the others (885 to 974 a second) on the ESP32, S3 and C3. Two causes, both in QEMU:
  its timer groups counted a new period from the moment the alarm's callback ran, not from the alarm (patch 0025; the systimer had the same fault, 0022), and with a
  network an idle chip slept by the host's clock past its next timer when the host woke up late (patch 0026). Now 1000, also on a busy computer.
- An ESP32 timer whose interrupt came more than a period late stopped for good: the counter had passed the alarm's value when the interrupt enabled it again, and the
  TRM (10.2.3) lets it fire at once. spikes/timer-late.
- A twin that gives a pin to two peripherals proves nothing on esp-emulator, which does not show pin conflicts; a chip select on another pin does.
- ESP-IDF's `adc_continuous_start()` keeps a mutex in the task that calls it while the stream runs, and FreeRTOS gives an inherited priority back only when a task holds
  no mutex. After Wi-Fi's event task had waited once for the application, the application stayed at priority 20 and its own tasks (priority 5) stood still whenever it
  computed (8 beats of 10 a second on the ESP32-C6). Verino a3bc643 starts the stream in the timer task. spikes/stream-lock.

## The pace of an app with a network (2026-12-26, phase 27/03)
- An ESP32 app with a network ran at 0.46 (ESP32), 0.58 (S3) and 0.76 (C3) of real time and used a quarter to 0.4 of a core: it was waiting, not computing. The slice
  length changes nothing, `sleep=off` gives 1.0 but lets the firmware's timeouts end before a server answers.
- Two causes in QEMU's `-icount sleep=on` (patch 0027): each idle wait ended a little late and nothing made up for it; and with two cores the timer of the wait was
  sometimes gone (the kick between the cores), so that the chip stood still for the 0.5 s after which the user network wakes QEMU. Now 1.000 on all three.
- A slice that takes long without processor time is a lost wake-up: `gdb -p <qemu> -batch -ex "thread apply all bt"` during it shows what the main loop waits for (its timeout).

## Time awake and asleep (2026-12-26, 28/01)
- Renode's WFI hooks see a clock that moves in steps: a CPU that SysTick wakes each millisecond seemed to run 4 to 6 % of the time (STM32F411). `ExecutedInstructions / MIPS` gives
  the truth (17 000 instructions a second, 0.02 %); it starts from 0 at a reset, so PowerTime.cs adds up. The hooks are good for STOP, whose length is far above a step.
- QEMU with `-icount`: executed instructions are the running time, the jumps of the clock the waiting. While the RTC models sleep the CPUs stand still (patch 0029; before, they spun and those instructions were left out).
- The start of ESP-IDF runs 0.4 s on the ESP32, 0.26 s on the S3 and 0.08 to 0.14 s on the C3 at QEMU's 30 million instructions a second, each time a deep sleep ends: in an app that
  sleeps deeply, this is most of its running time, and a real chip is several times faster there.
- `NO_SLEEP` as a macro breaks the ESP32 ROM header rtc.h, which has an enum value of that name.

## Current and battery (2026-12-26, 28/02)
- The BME280's data sheet has the whole formula (section 9.5: 205 uA in the first millisecond, then each measurement's own current); with the BMP280's numbers it gives that part's Table 12
  within 1 %, which is a check nobody typed.
- `on` and `off` as YAML keys are true and false: quote them in a model's `current:`.
- A run of a few cycles is off by a part of a cycle: `from` in the middle of a sleep and a length of whole cycles keep the ends out of the average.
- A wait of the ESP32 family ends at the next tick (10 ms with the default FreeRTOS): 30 ms of waiting in two pieces were 48.

## Stack depth (2026-12-26, 29/01)

- FreeRTOS' tasks can be found from outside: the ready, delayed and suspended lists plus `pxCurrentTCB(s)`; the first 68 bytes of a control block (stack pointer, two list items, priority,
  stack, name) are the same in ESP-IDF's kernel and in the plain one. ESP-IDF adds the stack's end behind the name, on two cores with the core's number between them.
- Two tasks that differ only in the number of equal frames give a test without a guess: the difference of their depths is exactly frames times the compiler's `-fstack-usage` (72 bytes on
  Cortex-M, 80 on the ESP32-C3, 96 on the ESP32). On the C3 12 bytes more: the end of a frame that only an interrupt's saved registers write.
- An overflowed task has its stack pointer below its stack: a check that calls that "another layout" hides just the task one looks for.
- QEMU's monitor (`pmemsave`) reads RAM between two slices; Renode's bus refuses nothing, but a read of RAM from C# (`ReadBytes(..., onlyMemory: true)`) touches no peripheral.

## Heap (2026-12-26, 29/02)

- newlib-nano keeps three words that tell everything: `__malloc_sbrk_start`, the static `heap_end` of `_sbrk()` (the ELF calls it `heap_end.0`) and `__malloc_free_list`, a list in the order
  of addresses whose chunks begin with their size. In use = given out less the list. A block takes its size rounded up to 4, and 8 more.
- ESP-IDF's `registered_heaps` leads to every region; the region's own record (lock, free, least free, size) lies at the region's start. The lock in between has another size on each chip:
  look for the word that repeats the region's start. A block takes 4 bytes more.
- A slice can end in the middle of malloc(): a list out of order or a free count above the size means "ask again later", not a leak.
- The low point of five parts of the run tells a leak from buffers that come and go; the rise from start to end does not, a buffer taken once lifts it too.
- `_sbrk()` of libnosys has no limit: the heap and main's stack run into each other without a word (spikes/heap, nucleo_g071rb_over: 100 requests go on as if nothing were wrong).
- An STM32 scenario without `systick_hz` runs its app at the wrong pace (a wait of 101 ms took about 140 on the F411: 72 MHz assumed, 100 real): anything measured per hour is wrong then.

## A sleeping ESP32 costs no computer time (2026-12-27, 29/04)

- A model that lets a CPU poll a register until something happens costs more than one that computes: with `-icount` every register read ends QEMU's translated block. Ten seconds of light
  sleep took 32 s on the ESP32-C3 and 18 s on the ESP32.
- Standing still needs no change per architecture: `cpu_thread_is_idle()` and `cpu_can_run()` in system/cpus.c see one flag (patch 0029). The power states agree with the old engine within
  1.3 ms in 8 s on all three chips, so the flag changes the speed and nothing else.
- An old reason against a simple solution ("the jump passes the end of a slice") had gone with patches 0021 and 0026, which were made for something else: try it again before working around it.
- What is left is the start after a deep sleep: 0.35 s of the ESP32 take about 1.8 s, on the S3 0.5 s.

## Which functions ran (2026-12-27, 30/01)

- Renode: a hook on a function's first address (`TranslationCPU.AddHook`) that takes itself away when it fires costs nothing: 52 calls in 8 s of an app, where `SetHookAtBlockBegin` had 33 million
  and took 1.75 times as long. A hook ends a block: with one on every function of the firmware idle and sleep times moved by up to 0.1 ms in 8 s, with the app's own not at all.
- QEMU: `-d in_asm -dfilter <address>+1,...` logs a block when it is translated, only where a function begins; with the filter a few lines, without it 5 to 11 MB. It goes to the log that also
  has the trace events (flash erases): do not give `-D`, or simora/flashwear.py finds nothing.
- Whose function: STM32, nRF52 and i.MX RT builds of PlatformIO have no debug information, so the app's own object files tell it. A static function appears in the ELF file after the name of its
  source (STT_FILE), which tells two of the same name apart. GCC writes a lambda of an unnamed namespace as `...M Ul...` in C++20.
- PlatformIO: `-DX=(4)` in build_flags reaches a shell without quotes for some files: numbers only.

## Which lines ran (2026-12-27, 30/02)

- No blocks needed: the same hook that fires once, on the first address of each line. On QEMU the `-dfilter` takes the functions' ranges, and every instruction of a logged block ran.
- An optimised build does not say which lines ran. The compiler merges two lines at one address, turns `if (x) y = 1;` into an IT block or a conditional move whose address is always passed, loads
  a constant of a branch before the branch, and leaves the mark of a common `return` on one of its paths. GCC 12 and 15 mark what does not begin a statement (is_stmt 0), GCC 7 does not.
  -Og is no better: two lines that ran were "never". With -O0 every line with code agrees with gcov.
- `DW_AT_producer` has the compiler's options, the last -O counts; `DW_AT_stmt_list` leads from there to the file's line table.
- PlatformIO throws away all build directories of a project when platformio.ini, an environment variable in it (VERINO_DIR, spelled differently) or the list of source files changes, and two `pio run`
  in one project at once destroy each other's.
- Renode's snapshot brings a CPU hook back switched off, and AddHook at the same address then adds to the dead one: after Load every hook must be removed and set again. Until 30/03 a scenario
  with `hibernate` and `coverage` said "never ran" about code that did.
- A setting in the build base's platformio.ini costs every user's slot a full build. What changes often goes through a file that a `pre:` script looks for (simora/buildbase/src_flags.py).

## Firmware without Verino (2026-12-27, 31/01a)
- Arduino's board files for the ESP32-C3 and S3 ask for QIO flash; everything here was built DIO, so nobody saw that QEMU's GigaDevice flash refuses the quad-enable
  bit. "Failed to set QIE bit" in the bootloader is not yet the end: `esp_flash_init_default_chip()` gives up later and the chip restarts for ever.
- The bit alone is not enough: the app then starts, but every flash read by command (NVS, not the cache) came back shifted, and only a counter that must survive a restart
  shows it. m25p80 counts dummy clocks in bytes; Espressif's controllers send 8 clocks as one byte. In DIO and QIO on the ESP32 the address phase has 28 bits and holds the mode bits.
- An S3 app that asks for its clock at 240 MHz (Arduino's `setCpuFrequencyMhz`) called abort(): Espressif's names for PLL_FREQ_SEL were the wrong way round.
- A simulator tried only with one library's firmware is a simulator of that library: `systick_hz` was right for Verino and 4.5 times wrong for a plain STM32Cube app.
- Renode keeps one SetHookBeforePeripheralWrite per unit: a second one silently replaces the first. ClockGate.cs had put out the watchdog model's hook on RCC, so clearing
  the reset flags did nothing on strict STM32 boards. The last model to attach calls the others now (`RccWrite`).
- An interrupt raised from outside on a loaded Renode snapshot before the machine has run leaves the CPU in WFI for good: the line is pending in the NVIC, nothing runs. `wake()` lets it run 1 us first.
- Peripherals' Reset() runs at every reset of the chip: what comes from outside (pin voltages of the STM32 ADCs until 42/01) belongs in the constructor.
- A loaded Renode snapshot has no hooks and no macros, and the monitor does not run `reset` for a loaded machine: a software reset in a woken live session started from an
  empty vector table. renode.py `wake` puts all three back; spikes/own-stm32 cube_nucleo_l476rg hibernates before its reset.
- Renode's F1 AFIO connects the timers' default pins only at a write of MAPR; an app that never touches AFIO had no PWM on them.
- ST's HAL files take a crystal of 25 MHz for the F4, F7 and H7 unless told; a Nucleo has 8. With the clocks computed from RCC such an app is wrong here too, as on the board.
- PlatformIO empties the whole build directory when platformio.ini changes.
- spikes/ ignores `CMakeLists.txt` and `sdkconfig.*` (PlatformIO writes them). One a project needs has another name or an exception in .gitignore.

## A full run after a driver left the apps (2026-12-27, 30/04)
- "Failed once, passes here" was four times something real: the builds here were older than the library. Build with the same commit before calling a failure chance.
- An app that starts 60 ms earlier moves every value read in whole milliseconds and every sampling phase. A scenario's range should come from what may vary, not from the last value.
- The heap check took low points only; one sample between two buffers hid a loss. A TCP server that closes first keeps each connection for 2 x LWIP_TCP_MSL (120 s).

## Zephyr, Arduino and Rust without Verino (2026-12-27, 31/01c)
- Zephyr on the i.MX RT1064 starts at the flash configuration block (0x70000000) and has its vector table at 0x70002000: the entry of the image vector table at 0x70001000 says so.
  Renode takes the lowest address and keeps SP and PC from that guess; setting VectorTableOffset alone does not change them.
- Zephyr's nRF clock driver starts the LFCLK from the RC first, then writes LFCLKSRC and starts it again while it runs. LFCLKSTAT.SRC is the source that runs, LFCLKSRCCOPY the one asked for.
- The Arduino core for the nRF52840 DK numbers its pins its own way: D11 is P0.23 (variants/nRF52DK/variant.cpp). Its `delay` and `millis` poll the RTC: slow in Renode.
  Most of a read of COUNTER was bringing Renode's clock up to date. `SimoraNrfRtc` (NrfCount.cs) keeps the value for an eighth of a tick: 1.2 s took 19.0 s, now 10.7 s, with the same
  numbers printed. The rest is the way from the translated code to C#, about 2 us for each read; looking at the clock on every 64th read only saved 1.5 s more and moved the counts.

## Buses through ST's HAL (2026-12-27, 31/02a)
- Verino's drivers never asked these things of the models, so nobody saw them missing: I2C, timer and UART transmit requests of the DMA, ADC sequences and continuous
  mode, two bytes in one access of an SPI with a FIFO, the F1's output register behind an input pin.
- A model without time breaks loops that count: `HAL_I2C_IsDeviceReady(..., 1000 trials)` gave up in the EEPROM's 5 ms write because a refused address took no time.
- Flags that come together where the chip has them one after the other choose another path in the HAL: BTF with the first TXE sent `HAL_I2C_Mem_Write_IT` past half of the
  memory address. RXNE of an SPI with FRXTH = 0 comes with the second byte, not the first.
- Renode's stock units drop bits they call reserved, and a read-modify-write then loses them: USART CR3.DMAT (F1, F4), TIM DIER's DMA enables, SPI CR2.DS and FRXTH.
  A write hook and a read hook keep them (Stm32DmaAsk.cs). `SIMORA_RENODE_NOISY="spi1"` logs every access; look there first, then delete the log.
- NACKF and STOPF need their distance (3 us in fast mode). ST's HAL reads the status several times in one turn of its loop: when both came between two reads a refused
  address was a success, and an EEPROM in its write cycle lost two pages of three (spikes/i2c-memory on six boards). Only the full run saw it: 02a's own rows passed.
- A hook that holds a `PropertyInfo` breaks Renode's Save ("Pointer or ThreadLocal or SpinLock"), so a paused session or `hibernate`: look members up by name each time.
- `HAL_SPI_*` on the L4 and F7 writes DR with 32 bits although it means two bytes; on the G0 it writes bytes and reads two of them for each RXNE.
- A C# class of one included file is not found by another one that Renode compiles later when the first comes from its compiler cache: put the shared text into both
  (`model_file` in renode.py) and find methods across files by name.
- On the F1 `GPIO_InitTypeDef.Speed` left 0 means input. A test app has bugs too: read the register log before mending the model.

## Buses through ESP-IDF's drivers (2026-12-27, 31/02b)
- A status bit that is always "done" is enough for a polling driver and hides that the interrupt never comes: the ESP32's SPI_SLAVE read TRANS_DONE | TRANS_INTEN
  forever, `spi_device_queue_trans()` without DMA waited for good. Ask of every unit: who raises its interrupt line?
- I2C stopped at an END command is not a busy bus. ESP-IDF's asynchronous mode sends in pieces and looks at BUS_BUSY between them; with 1 its interrupt spun until the watchdog.
- LEDC: `ledc_set_fade_with_time()` works in the unit, not in the CPU. A model that takes the new duty at once must still step the fade and end it with DUTY_CHNG_END.
- A pause after a line that a scenario waits for: the scenario looks at the pin after the line, and the next row had already begun to fade it.

## Arduino sketches and libraries (2026-12-28, 31/02c)
- A library that waits on `DWT->CYCCNT` (Arduino's `delayMicroseconds()` on STM32) hung for ever: Renode's STM32 platforms have no such unit and a read gave 0. Dwt.cs. The
  sign is a log full of "ReadDoubleWord from non existing peripheral at 0xE0001004".
- I2C v1: ADDR falls when SR1 was read after it rose and then SR2. HAL's interrupt handler reads SR2 first; a model that took that for enough lost ADDR, the read of one byte
  never got its NACK and STOP, and 65536 bytes ran over the stack. A 16-byte read worked: try one byte too.
- A soft reset of a sensor puts its registers back, not the weather: the BME280 model forgot the scenario's inputs, and Adafruit's `begin()` starts with a reset.
- The ESP32 has two LEDC groups. ESP-IDF examples and Verino take the low-speed one, Arduino the high-speed one first (QEMU patch 0032).
- Arduino on the ESP32 uses VSPI, which is `spi3` in a scenario; on the G474 I2C1 has no SCL on PB6; the console of the G071 and G474 Nucleo is LPUART1, beside USART1.
- `lenient: true` also makes the parts lenient: an EEPROM is then written at once. To get past one rule of the chip's setup, set the pin in the sketch.
- Two first PlatformIO calls at once on a new computer: one ends with FileExistsError (its core folder), and of two first ESP-IDF builds the second removes the Python
  environment of the first (espidf.py, ensure_python_venv_available). A check that builds in parallel does the first build alone.
- STM32duino 2.x `pulseIn()` answers 0 on pins 8 to 15 of a port: it keeps the pin's mask in a uint8_t (cores/arduino/wiring_pulse.cpp). The same sketch read an HC-SR04
  on PA4 and PA5, and a loop of digitalRead() on PB15; look there before the sensor's model.

## SPI by hand (2026-12-28, phase-31/05b)
- A part's answer is due before the firmware's byte is in, so the engine asks for it at the byte's start: a copy of the model answers a byte of zeros (0.03 to 0.15 ms). Only a part that
  answers within the byte that names the channel (MCP3008, XPT2046) is asked again after each bit. `tests/test_wires.py` holds every model to it; it found the SX1262 answering its first
  byte with what that byte says.
- By hand a wrong clock mode can work: a firmware that reads MISO after the sampling edge gets the bit that the edge brought (MAX31865 in mode 0). A unit samples at the edge. The check
  firmware reads before it.
- A select counts once the firmware has driven it high: a pin that becomes an output with a 0 in its latch would select its part before the first `digitalWrite`.

## I2C by hand (2026-12-29, phase-35/03)
- Libraries release a line in three ways: an open-drain output, "output 0, else input with pull-up", and "write 0 while it is an input, then make it an output". The third found that Renode's
  STM32F1 port drops BSRR and BRR writes for input pins (the chip's ODR takes them); PinParts.cs puts them into ODR.
- `ModelServer.wires` is an object with the pins, `SpiBusServer.wires` a dict: in renode.py `hand_wired()` asks a part for it before its `server` attribute, which is the TCP server.
- The nRF5 Arduino core numbers the nRF52840-DK's pins as the nRF52-DK's: A0 is 14, and "pin 3" is P0.14.
- The pins of such a bus look alike from outside (two open drains, two pull-ups or two plain outputs): `hand_i2c()` in simora/pinscan.py proposes the pair, never the order.
- `OUTPUT_OPEN_DRAIN` is no macro in the STM32 core: `#ifdef` does not see it.
- A part that keeps SDA low also answers: every address reads as acknowledged and every byte as 00, until the clocks of that very transfer free the line. A driver that only looks at the acknowledge never notices,
  one that waits for a free SDA without clocking stands still. Keeping SCL low loses the firmware's edges when it does not look at SCL, and every byte reads FF or 00 (41/03).
- A key that is given everywhere can hide that it is no longer needed: the F767 and H743 had followed the firmware's clocks for ten phases before anyone left `systick_hz` out (41/01).

## Nuvoton M031 on Renode (2026-12-28, 33/01a)
- Renode's timers cost real time at every read: `TIMER_Delay()` reads CNT and CTL in a loop and took 14 s of real time for a second with `SyncTime()` in each read. Now once per time slice, and
  the instructions that ran since then count on (Numicro.cs `Count`): 6.5 s, and one second still ends after one second. Timers used through their interrupt cost next to nothing.
- The package's `SystemCoreClock` starts with 96 MHz, the chip with 48: without `SystemCoreClockUpdate()` every `CLK_SysTickDelay()` lasts twice as long. The chip does that too.
- StdDriver's retarget.c leaves "text without a line end" in newlib's buffer: the scenario sees it with the next line.
- C#: `ulong` and a conditional with an `int` do not mix (CS0266): write `0u`, `2u`. Files loaded by `include` are compiled apart and cannot see each other's classes.
- StdDriver's I2C functions give up only after `SystemCoreClock` rounds of a loop, seconds of time: a firmware that looks at SDA first (GPIO `PIN` reads the pad whatever its function) sees a held bus at once.
- The package's I2C_SingleByte_Master reads right after a write. Its partner is a second board; a real EEPROM would refuse the read for 5 ms, an FRAM (mb85rc256v) does not.
- SPI's automatic select stays low through a burst when SUSPITV is below 3, and rises between words from 3 on (manual, figures 6.14-6 and 6.14-7). `SPI_Open` sets it to 0.
- Nuvoton's package since its commit c314cbf (2026-08-28): `PWM_ConfigOutputChannel` and `BPWM_ConfigOutputChannel` no longer set the level at the zero and period points. By the manual
  (6.12.5.12) the pin goes high at the first compare and stays there, so the samples PWM_OutputWaveform and BPWM_OutputWaveform make no wave. Call `PWM_SET_OUTPUT_LEVEL` after it, as
  PWM_DutySwitch does. Read from source and manual and seen in the simulation (pwm-wave and its twin), not on a board.
- ADC_ADCR's RESET bit is protected and `ADC_Open` writes it, in samples also with the registers locked: the write of that bit is ignored and the rest works.
- On the 2 KB of RAM of the smallest part newlib's line buffer for `stdout` (1 KB from the heap) leaves the stack 384 bytes, and `printf` runs over them; `simora stress` found it.
  `setvbuf(stdout, NULL, _IONBF, 0)` gives the 1 KB back.

## Flash, CRC and divider of the M031 (2026-12-28, 34/02)
- Files loaded by `include` cannot share classes: units that ask `SimoraNumicroSys` have to stand in Numicro.cs.
- A one-shot LimitTimer refused a new `Limit` and `Value` ("Value cannot be larger than limit") in either order; `machine.ScheduleAction` with a turn number does the same and is simpler.
- A unit without `AllowedTranslations` answers 0 to a half-word read, silently: HDIV_Mod reads its remainder that way.
- CONFIG2 reads 0xFFFFFF5A after an erase, and the data flash (from DFBA on) needs no APUEN: both are only in Nuvoton's driver and FMC_RW sample, not in the manual's text.
- The FMC's CRC-32 is `zlib.crc32(b)`. Until 34/06 the model left out the inversion at the end: figure 6.4-23 shows it only as two small inverters, and Nuvoton's CRC_CRC32_PDMA compares the value with its CRC unit's.
- FMC_RW says "Completed" also after "test failed!": a scenario has to look for each test's own line.

## Power-down of the M031 (2026-12-29, 34/03)
- Renode's NVIC stops SysTick as soon as SCR.SLEEPDEEP is set and the core waits; on the M031 that needs PDEN too. SimoraNumicroSys keeps the bit to itself and slows SysTick to 1 Hz in power-down.
- A byte that wakes the chip is there only a character time later: a firmware that goes back to sleep after the wake-up interrupt loses it. Our own sleep.c did.
- `CLK_PowerDown` with the registers locked sets SLEEPDEEP but not PDEN: everything works, at 3.85 mA instead of 12.5 uA. Only `power_time` or `battery` in a scenario sees it.
- The runner looks at the UART once per slice of 100 ms: a `within` below that does not separate two causes in the same slice.

## UART modes of the M031 (2026-12-29, 34/04)
- The receive time-out needs a byte in the FIFO: a handler that empties the FIFO at every byte (level 1) never sees RXTOIF. Our own Modbus master waited for ever; a level of 14 leaves the bytes in.
- TXEMPTY is set when the last byte *begins*, TXEMPTYF when its stop bit is out: a direction pin that follows TXEMPTY cuts the last byte off.
- The CPU's instructions of the running block are not in the machine's time yet: a unit that measures where in a byte a pin moved calls `cpu.SyncTime()` first (`sys.Sync`).
- After auto-baud UART_BAUD holds the measured clocks, and the divider adds 2: Nuvoton's sample prints 57485 for 57600. The text of the manual leaves that open, its figure 6.13-3 does not (BRD = m / 2^n): look at the figures too, a text dump of the PDF hides them.
- newlib keeps a line until its end: what UART_RS485 prints without a new line shows only with the next address.

## Capture on the M031 (2026-12-29, 34/05)
- Our build with Nuvoton's package linked a function that the package does not have (CLK_SysTickLongDelay) to address 0 without a word: `--no-warnings` hides it. build.sh now has -Werror=implicit-function-declaration.
- PWM_Capture and BPWM_Capture as they come make no wave to measure: the package's PWM_ConfigOutputChannel again (see 33). With the level given they read 19200 and 64000 as their text says.
- The addresses from 0xDFFE0000 on are the nRF52840's SPI units: something new for all Renode boards goes below 0xDFF30000 (Waves.cs is at 0xDFEF0000).
- The first level that a scenario gives a pin is an edge like any other: UART_Wakeup's nCTS did not see the second one because the first had been left out.

## PDMA of the M031 (2026-12-29, 34/06)
- In a list of tables the registers' own table (OPMODE 2) moves nothing, it only points to the first; an entry with OPMODE 2 goes on to its NEXT, one with OPMODE 1 is the last. One software request carries a burst channel through all of them; TBINTDIS is looked at in a list only (SPI_PDMA_LoopTest sets it in basic mode and waits for the flag).
- Timers ask the PDMA and the ADC without their interrupt being enabled, though the manual says "interrupt signal": Nuvoton's samples do without TIMER_EnableInt and TIMER_EnableCaptureInt.
- PWM_PDMA_Capture gets its three values in the right order only when the first edge fetched is the one that CAPORD names; the manual's text speaks of the order alone.
- A sample that ends without a line end keeps its verdict in newlib's buffer (CRC_CRC32_PDMA): build.sh adds one.
- PDMA requests are levels that a unit holds (`sys.Requests`) and pulses (`sys.Ask(number)`, timers); a unit calls `sys.Ask()` when its level may have changed. `sys.ByDma` tells the PDMA's read of ADPDMA or PDMACAP from the CPU's.

## USCI of the M031 (2026-12-29, 34/07a)
- The buffer holds two received words and there is no FIFO: Nuvoton's USCI_UART_TxRxFunction prints inside its interrupt and loses bytes that come without a pause. A firmware that moves from a UART to the USCI needs flow control, PDMA or a short interrupt.
- With a receiver that finished at the end of the stop bit, nRTS came at the very moment the sender took its next word: one word too many. It finishes in the middle of the stop bit, as on the chip, and the other half passes before the next start bit.
- Auto-baud is exact here, unlike UART0's (figure 6.18-5): the counter runs from 0 to N, half of N goes into CLKDIV and the divider adds 1. It fits only when CLKDIV and DSCNT were the same before.
- UART1's nRTS goes up after its first byte (RTSTRGLV 1): our own test that sent eight bytes before reading any stood still. The failure's note named the right side.
- One Renode peripheral can be a UART (UARTBase) and carry an SPI part: it implements IPeripheralContainer<ISPIPeripheral, NullRegistrationPoint> itself.

## I2C on the USCI (2026-12-29, 34/07b)
- USCI_PROTCTL has another reset value in each protocol's chapter (0x300 as SPI, 0 as UART and I2C). With SPI's value left in, I2C began with the monitor on and a UART with waking by data on.
- `TIMER_Open(TIMER0, TIMER_CONTINUOUS_MODE, 1000000)` does not count microseconds: it sets the rate of the compare match and leaves the prescaler at 0. For a stop watch set TIMER_SET_PRESCALE_VALUE too.
- A timer that a register write starts needs `sys.Sync()` before it, or it begins at the start of the CPU's block.

## Addresses that nobody answers (2026-12-29, 35/02)
- Each I2C unit tells an address without a part once ("nobody at I2C address 0x76": Renode's log, QEMU's stderr). A part that refuses for a moment (SHT4x while it measures, a closed TCA9548A channel) is there and is
  not told.
- esp-emulator hands Simora only the addresses that it claimed: all of 0x08 to 0x77 are claimed on a bus whose pads the scenario names, and refused like an empty bus.
- Without its display, own-arduino needs 4 s more on the F767 than on every other board: Adafruit's library calls `Wire.setClock()` right after a refused write, and at 216 MHz the core clears
  PE before the STOP that follows the NACK (3 us in the model). By the manual PE = 0 resets the flags, so STOPF never comes and Wire waits 100 ms for each write. The model is right.
- An app that starts the chip again for ever (a missing sensor) has its pins set up for 1 ms or less of each round: `Scan._between_starts()` takes the time of a round from the number of
  restarts and looks 300 times in each. On Renode a round is as short as 0.6 ms, since its UARTs take no time, and costs some 40 ms of computer time: nothing waits for
  virtual seconds there. esp-emulator looks at its debugger port every 10 ms: `registers_of()` asks for all
  registers of a look in one packet.
- SAM D21 (47/06): Arduino's SAMD core waits in `delayMicroseconds()` with `subs; bne`, three cycles for two instructions. With Arm's 0.95 DMIPS/MHz as the rate the 10 us for an HC-SR04 were 7 and no
  echo came. The rate of a core whose sketches count loops is the one of that loop (samd21.MIPS_PER_MHZ), not a benchmark's. `pulseIn()` then reads 25 % too much, which 0.95 made 76 %.
- `fault: stuck` on the SAM D21 (47/06): SimoraSamPort's output says nothing when a pin is let go, so I2cHold.cs counted no clocks and the bus was never freed; it uses the port's Watch now. Every new chip needs
  the spike faults (stuck, stretched, halted), not only the buses' own scenarios.
- Where those 40 ms go (40/01; BlackPill, Arduino): 20 in `delayMicroseconds()`, which reads `DWT->CYCCNT` 11000 times in a round, 10 or so in code that is translated anew, 3 in the reset. Reading a
  register costs Renode 1.45 us whatever it does; a `SyncTime()` in the model made it 13. Dwt.cs brings the clock up to date every 5 us and counts instructions in between.
- The reset macro does not load the ELF again when all of it is in flash: the flash keeps its content over a reset, only the vector table's address must be told. A firmware that erased
  its own code stays erased now, as on the chip.
- A step ends after 200 restarts within it (`HOPELESS` in simora/runner.py): 30 s of an app that restarts at once would take 40 minutes.
- Renode: `cpu PRIMASK` works, `cpu GetRegisterUnsafe 18` is CONTROL; the active exception is read from ICSR (0xE000ED04).
- PlatformIO empties `.pio/build` of a project when its platformio.ini changes: a new environment rebuilds the others.

## SPI bytes that nobody gets (2026-12-31, 39/03a)
- `GPIO.AddStateChangedHook` hears every output of a Renode port, whatever its model; a pin's first fall counts only after it was high, since an output starts low before the firmware sets it up.
- The chip select is the pin that was low for the most of the bytes: a D/C line is high for the data, a lamp falls once. The same first in both: the one that fell more often.
- SpiNobody.cs registers a listener on each unit without a part, after the parts. Nuvoton's units answer MOSI wired to MISO only while they have no part: no listeners with `pin_wires`.
- QEMU (patch 0037): the ESP32 units drive a chip select of their own (ESP-IDF) without a change of the pin's GPIO level: `hw_cs()` tells it to the same count.
- esp-emulator hands over a transfer only for a claimed chip select: every free pin is claimed on a bus without a part, and the level of all pins comes with the transfer.
  On a bus with parts such claims would mislead `_spi()`, which takes "no known select is low" for the unit's own chip select.
  So pins that fell are claimed there only once the firmware has driven every part's select as a GPIO (`_ask_free()`, 40/04): a full registration again, by the same name, in the middle of
  the run; a second name or the new claims alone hang the emulator. It does not answer its debugger port while it waits for a transfer's answer.
- The select that the unit drives itself is low in the transfer's levels on the C6 and high on the C5, and never falls: `spi_nobody()` reads it from the pin matrix.
- LPSPI registers its parts by number, the others by NullRegistrationPoint.

## Verino on the M032 (2026-12-30, 36/03)
- A PDMA list table that has not begun has a count of its own: 0 there reads as "255 of 256 samples are in". Load the full count before the first request (spikes/stream-start).
- TMRnSEL starts at bit 8 of CLK_CLKSEL1 and WDTSEL at bit 0: a field value shifted by the timer's number alone lands in the protected bits. The model named the register, `chip setup` in the hint says so.
- The CPU stands still while the flash works and SysTick goes on, so 20 ms a page are missing from millis(). A loop in RAM that counts COUNTFLAG keeps them (spikes/time-kept: 96 pages, off by less than 1 ms).
- The 38.4 kHz oscillator may be off by 15 %: 128 of its clocks against micros() take 3.3 ms and give its rate. Checked once with 43000 Hz put into Numicro.cs by hand: spikes/time-kept still passed.

## Pin parts on the M032 (2026-12-30, 36/04)
- A 1-Wire part never saw the reset pulse of an open-drain pin: PinParts.cs took the port for an STM32 one and read bits 1:0 of MODE, where only 1 (push-pull) is an output there; the M032 has
  2 (open drain) and 3 (quasi-bidirectional) as well. Each new port needs its own `Watch...`; run gpio-dht, gpio-ds18b20, gpio-scale and gpio-sonar on every new family first.

## Where a full scenario run spends its time (2026-12-30, 37/04)

- A build goes on in 88 % of the time of a part on Actions (JOBS=3, builds one at a time); runs are hidden behind it. A faster engine or skipped runs save at most 12 %.
- An ESP-IDF build takes about 79 s there and there are 307; `scripts/scenarios.sh` prints builds and runs per engine as `time:` lines.
- Two ESP-IDF builds of the same source differ in esp_app_desc (time, ELF SHA-256), the bootloader's build time and the closing SHA-256, nowhere else (one ESP32-C3 example).
- PlatformIO's `build_cache_dir` keeps generated files too: `sections.ld` of one sdkconfig is given to a build with another ("Contents of segment at SHA256 digest offset 0xb0 are not
  zero"). Do not switch it on for ESP-IDF projects whose configuration changes. A macro in `build_flags` is on every file's command, so each value compiles ESP-IDF again. (38/01)
- Two Actions runs of the same code differ by up to 1.75 times per job: compare with something that did not change, such as the Renode runs of the same scenarios. (38/01)

## The ESP32-S3's ADC calibration (2026-12-31, 38/03)

- ESP-IDF calibrates the S3 from the eFuse: BLK_VERSION_MAJOR (BLK2 bit 128) = 1 and the codes at 850 mV, each stored as its distance to the next attenuation's; unit 2's as distances to
  unit 1's, with 12 dB of unit 2 alone in BLK1. The codes of the nominal ranges (950, 1250, 1750, 3100 mV) fit the fields, so the formula gives the eFuse.
- After that line it takes away a polynomial, up to 188 mV at the top of 12 dB. A straight model would read wrong by that much, so the model gives the inverse (as the C3's): raw codes of
  before are up to 6.5 % higher now, and 12 dB ends at 2912 mV. The error terms of both units differ.
- QEMU's S3 eFuse file is BLK0 and BLK1 with 6 words and nine blocks of 8, without a header.

## The CPU's speed follows its clock (2026-12-31, phase-39/01)
- `PerformanceInMips` can change while the firmware runs, but only between two time slices: `LocalTimeSource.ExecuteInNearestSyncedState`. It is a whole number, so 7.6 MIPS are 7.
- Who turns instructions into time must add them up at the speed they ran at (PowerTime.cs); one division at the end is wrong as soon as the speed changes.
- `int(a or b if c else d)` is `(a or b) if c else d`: the scenario's `mips` did nothing on any chip but Nuvoton's since phase 33.
- A run goes in slices of 100 ms (`QUANTUM`): a step's `within` counts from the end of the slice that met the step before, and is looked at after a slice. 323 ms passed a `within: 206ms`.
  `power_time` measures how long something ran to a per mille.
- A line of the console has its own time (40/02), that of its newline: LineTimes.cs on Renode, patch 0038 on QEMU, one number per newline in `lines.txt`, simora/engines/lines.py; the engines'
  UARTs take no time, so it is when the firmware wrote it. Cost with 1000 lines a second: 5 % on Renode, nothing on QEMU.
- With exact windows 3 scenarios turned out to live from the end of the slice: 1 s for a restart of the ESP32 that takes 1.001 s, 4 s for the fourth line of one a second, a line that
  held the words of another. And a PWM after a line is measured from the line to the end of the window, not from the end of the slice (`_pin_since`, `_pin_until`).
- esp-emulator gives the bytes of UART0 a time only with `--console usb-jtag` and a claim on UART0; then what the ROM and the bootloader print is lost, `rst:0x` too. So it is stopped every ms
  while a step runs (or a 10,000th of the step's window, `Run._fine()`): 0.1 s more for a virtual second, and a line is up to 1 ms late.
- A boot is as slow as the clock it runs on now (the L476 needs 0.8 ms to its PLL at 4 MHz). With `systick_hz` in the scenario SysTick already runs at the full clock then, so `millis()` gains some ms
  before the app starts. A scenario that wants the first second to the millisecond breaks; without `systick_hz` and `timer_hz` the units follow the firmware too.

## A falling supply on the ESP32 family and the nRF52840 (2027-01-01, phase 42/02)
- ESP-IDF 5.5+ leaves ANA_RST_EN set from the bootloader until the app's brown-out driver starts: a sag that outlasts the software reset holds the S3 and C3 in a reset of the whole chip,
  and the app later reads a power-on. Only a short sag reads as a brown-out. The ESP32 has no such bit: it restarts again and again with the software reset's cause.
- QEMU's GPIO model forgot its outputs at a reset without telling the runner, so a pin that was high stayed high in the events. An output signal that means "simple GPIO" is 256, on the C3 128.
- nRF52840: with POFCON on and VDD under the level the NVMC writes nothing. Firmware that saves on POFWARN has to turn the comparator off first, and a page erase takes 85 ms of the capacitor's time.

## A held clock on the chips' own I2C units (2027-01-01, phase 42/04)
- SCL low is no busy bus on the STM32's second I2C: BUSY needs SDA to fall while SCL is high, so HAL starts and runs into its time-out. The first I2C (F1, F4) sets BUSY for either line.
- ESP-IDF's driver ends a held clock by the unit's own limit (ESP_ERR_TIMEOUT after `scl_wait_us`, 13 ms at most on the ESP32), not by the limit of the call; a unit without it would hide that path.
- A fault of an I2C unit in QEMU goes over the GPIO channel, which opens only when a scenario, a page or `simora stress` needs it (`uses_pins`).

## A line held inside a transfer, and SDA held on the ESP32 family (2027-01-01, phase 43/03)

- ESP-IDF's I2C master gives the clock 2 ms (`scl_wait_us` 0) before a transfer ends with an error. Firmware that reads a part which stretches longer must set it; the ESP32's unit counts
  13.1 ms at most (20 bits of 80 MHz), the S3 and C3 far more. Verino sets 13 and 25 ms since.
- With SDA low these units see a busy bus and lose the arbitration of their START. ESP-IDF then clears the bus by itself: nine clocks by `SCL_RST_SLV_EN` on the S3 and C3, by hand on the ESP32.
  So an app on them never sees a part that hangs for nine clocks, and prints nothing of it; on an STM32 the app has to free the bus.
- A hold inside a transfer must end a little later than the time asked for when the engine only looks at byte borders: a byte that is on its way is finished first.

## Bytes that take their time (2027-01-01, phase 44)

- Renode's STM32 UARTs and QEMU's ESP32 UART sent a byte when it was written and never lost one. With real frame times ESP-IDF's start-up log alone takes 0.1 s at 115200 baud: an app starts
  later after power-on, and a scenario that compared `millis()` at the first line with a number had to widen it.
- ESP-IDF's brown-out handler (and a restart) waits only for UARTs whose clock is on in PERIP_CLK_EN and that are not in reset. These registers read 0 in QEMU, so the last message was cut off
  as soon as the line took time. They now keep what is written.
- The thread that read QEMU's GPIO channel could be behind when a step was judged: a pin's change came on time but was not seen (1 run in 20 on a busy machine, one job of a full Actions run).
  The runner now reads the channel itself after every slice. Anything that a second thread collects needs the same.
- A DMA that asks for a byte must wait for TXE and not for TC; ST's HAL ends a transfer at TC, a byte later.

- i.MX RT1064 (48/02, ImxrtLpuart.cs): `write()` returns two bytes before the end of the line (one in the data register, one in the shift register): 96 bytes at 9600 baud, room after 97.95 ms (97.92 by the
  formula), done after 100.03. Verino's console there had never set its rate: Renode's LPUART has none, so 50 examples passed at 1.25 Mbaud. A unit without time hides a missing setup; the model says it now
  ("lacks a baud rate"). Renode answers CCM_CSCDR1 with a constant: it is a register of Simora's now (reset value, PLL3 / 6 and not divided, from memory: not looked up in the manual).

## A console over USB (2027-01-01, phase 45)
- Arduino's core for the C3 and S3 (3.3) does not ask whether a cable is there but whether IN tokens come: `while (!Serial)` ends after 100 ms of them without a break, or at the second burst.
  A model with start-of-frame packets alone leaves such a program waiting for ever, though `usb_serial_jtag_is_connected()` of ESP-IDF, which looks at the frames, says yes.
- The ROM prints to the unit too. Without a computer its packet stays there, and the first thing that a late terminal shows is a line of the ROM.
- A second driver is worth more than a second board: TinyUSB found in its first run that clearing CTR did not lower the interrupt (ST's driver reads on and never noticed) and asked for the
  core's identity registers (GSNPSID, GHWCFG2 to 4), which no ST manual names.
- STM32G0B1: ST's USB handler first asks SYSCFG_ITLINE8 whether the shared line is USB's. Without that register the interrupt comes again for ever and nothing else runs.
- A bulk OUT endpoint with two buffers starts with DTOG_RX and SW_BUF equal and takes the first packet all the same: it waits only when they meet after a packet.
- ST's USB library stalls endpoint 0 IN as soon as the data of a request is out, before the status stage: a host that takes any STALL for a refusal stops at the first descriptor.
- PlatformIO's variant of the Nucleo-F446RE (ststm32 20.1.0) sets the PLL's output Q to 180 MHz and chooses it for USB: no USB on that board. The generic F446RE takes PLLSAI.
- A test program that looked at a UART without a FIFO once a millisecond worked for months, until a typed byte took 87 us: bytes typed by a script come without a pause.

## Room in a scenario's waits (2027-01-01)
- Every scenario was run with its board powered up 200 ms late (`inputs.late` of the ci workflow; `late: 0` runs the scenarios alone). What failed first was the tool: the parts' clocks start with the engine
  (`parts_start`), and time without power is not time in which the chip runs.
- Then: keys pressed at a fixed `at` before the firmware listens (now `after`, behind its first line), waits of 100 to 300 ms at the start, a pwm frequency with no room above its value.
- Right to fail late, since they measure a time from power-on: spikes/supply on the nRF52840, spikes/time-kept, verino's sleep scenarios with a button.
- A twin that fails only by its short window passes when the window is widened (nuvoton/scenario-sleep-lirc-uart): run the twins after every such change.

## Known libraries as they are (2027-01-01, 46/03a)
- A model written from one driver's view passes that driver. 7 of 30 I2C libraries failed on first try, on both boards alike, and each time the model was wrong, not the library: a register
  that a chip has and our driver never reads (revision, variant, settings), a flag (DATA_RDY), a second address (FRAM identity, magnetometer), a result that stays over a new configuration.
- Libraries poll the status byte alone and then read the whole frame: a model whose byte index runs on must put it back at the STOP (`i2c_stop`).
- A part with a second address names it in `SECOND` (simora/secondaddr.py). The name of its entry goes to Renode as a peripheral name: letters, digits and `_` only.
- A loop that counts its polls measures the bus: 200 status reads are more than 30 ms at 100 kHz and nothing on an I2C unit whose transfers take no time.
  So 46/03b gave the STM32's I2C its time: the address waits on a timer for what the transfer before it owed plus ten clocks, which needs no event per byte and left all 101 scenarios built here as they were.
- After a refused byte an STM32 v1 unit shows AF and neither TXE nor BTF; with those still set the HAL never looks at AF.

## Known libraries on SPI and pins (2027-01-01, 46/03c)
- Here the engines were wrong, not the models: the ESP32-C3 told 80 MHz and counted 160 (Arduino's `pulseIn()` measured twice the time), and on Renode the pin parts took the time of an edge from a clock
  that the DWT moves every 5 us only: a 10 us pulse of `delayMicroseconds()` read as 8 to 15 us. Our own drivers poll a timer and never saw either. Who measures an edge calls `SyncTime()` first.
- DallasTemperature looks for its sensors with Search ROM; a sensor without it is "0 devices", not an error.
- RadioLib asks an SX1262 for its name at 0320h, which the data sheet does not have: "SX1261 V2D 2D02".
- The glass of the common ILI9341 modules runs from right to left. Model and driver (`tft` of verino-drivers) both took it the other way round and agreed with each other; Adafruit's library sends
  MADCTL 48h, and its four rotations are turns, not mirrors, only on such a glass (tests/test_misc_devices.py).
- Four steps of 0.25 s added up in floats can be a hair less than a second: compare with a margin.
- STM32duino 3 calls the class of a second serial line `Uart` (`Uart line(PA3, PA2)`); `HardwareSerial` is an abstract class there now.
- Arduino's Ethernet library is MIT in most files and GPL/LGPL in w5100.cpp: not taken. On the C3 the core's own ETH class drives the W5500, and MQTT, HTTP and JSON run over it.
- An input that nobody drives (46/03e, found by Bounce2): QEMU's level_of() and Renode's ports gave 0. Now pulled_up() in esp32_gpio.c (read at each edge, so no bookkeeping) and Pulls.cs (told by writes of the
  port's registers) say it. Renode keeps PUPDR, but its F1 port drops ODR writes for inputs, where the F1 has the direction of the pull; Pulls.cs follows ODR, BSRR and BRR itself.
- A session that Renode writes to disk: a `bool?[,]` field in a C# model saves, but "Load" calls the whole snapshot incompatible (nRF52840, no long pause in the workbench came back). Find such a model by
  leaving peripherals out of the .repl, saving and loading without firmware. Hooks on registers are not in a snapshot: a model's `Watch` goes into `_watching`.
- Two build folders of QEMU: build (Xtensa) and build-riscv (C3). A change needs both.
- Not ours, and the same on a chip: `pulseIn()` of STM32duino keeps the pin's mask in 8 bits and never ends on pins 8 to 15 of a port; Adafruit's ILI9341 and ST7789 and FastLED do not build with
  STM32duino 3; Adafruit SPIFlash casts any transport to the internal flash on an ESP32; TFT_eSPI 2.5.43 writes to address 10h on a C3 with Arduino-ESP32 3.
- A text replacement in a check that no longer fits is silent: checks/heap_loss.py had lost its longer run since 46/02. It now counts what it replaced.

## ESP-IDF components as they are (2027-01-02, 46/03f)
- The registry's archives are zip files. A first build downloads; after a change of the manifest remove `.pio/build`, `dependencies.lock` and `managed_components` of the spike, or the old one is built.
- onewire_bus talks 1-Wire with an RMT sender and receiver on one open-drain pin: the receiver (simora_rmt_rx.h) notes the time between edges, and idle longer than `idle_thres` ends the frame.
  Such a pin needs each level at its very time, so that the part answers into it; a WS2812 line keeps the cheap way (a frame of edges told at once). `esp32_gpio_signal_live()` decides at TX_START.
- Setting a QEMU timer while no CPU is awake moves the virtual clock to the next deadline at once (icount, sleep off): inside one edge the sensor's answer and the receiver's silence then saw two times.
  `tz_warp_hold()`/`tz_warp_release()` (util/qemu-timer.c) keep an edge one moment.
- A sender that rests high (`init_level`, `eot_level`) drives its pin from the moment the matrix gives it: without that the first falling edge is missing and a frame is heard half a symbol late.
- SPI phases are bits, not bytes: 1 command bit, 6 address bits and a dummy clock are one byte of an MFRC522, 5 + 3 bits one of other parts. `esp32_spi_header()` packs them; clocks past the last whole byte only
  wait for a slow input. `SPI_TRANS_CS_KEEP_ACTIVE` (MISC/PIN bit 30) goes on with the same select: esp_lcd sends a command and its data so.
- After a software reset the ILI9341 wants 120 ms before sleep out only when it was awake; the ST7789's data sheet says the same of a sleeping one. esp_lcd_ili9341 waits 20 ms: right for its chip, and the model had refused it.
- esp_lvgl_port sets the mirroring of its own `rotation` after the panel's: a mirror set on the panel alone is lost.
- An SHT3x in periodic mode gives each result once; the next fetch before a new one is a refused read header, not old data.
- A descriptor that an `..._init_desc()` fills "may have been filled by the caller": start it with `= {0}`, or garbage becomes dummy bits.

## SAM D21 on Renode (phase 47)
- A busy wait that reads SysTick costs Renode about 2 us a read: Arduino's `delay()` on the Zero ran ten times slower than real time, at the same virtual time as a loop that reads a port. `cpu.SkipTime()`
  from a hook on SYST_CVR (`Waits` in Samd21.cs) lets time pass in steps of a two hundredth of the wait, at most 10 us; any other register access ends it.
- `LimitTimer` with `WorkMode.Periodic` begins again by itself at its limit: change only what differs in `LimitReached`.
- A SERCOM's software reset ends without its generic clock: Arduino's SPI library waits for it before it gives the SERCOM its clock, and works on every Zero.
- The DMAC keeps the count of the channel that it works for (ACTIVE.BTCNT with ABUSY); the write-back section has it only when another channel runs, or at a suspend or the end. A ring read through the
  write-back section stands still on the chip and in the model; the ADC, AC and DAC take events over the asynchronous path only.
- TC reads COUNT at once (the bus stalls), TCC shows an old value until CTRLBSET.CMD = READSYNC.

## Inputs of the i.MX RT and a refused byte (2027-01-02, phase 49)
- A watchpoint's hook runs before the write reaches the port. Renode's IMXRT_GPIO takes no level for an output, so the pull of a pin that had just become an input was lost and a freed I2C line stayed low: the port
  tells after the write (ImxrtGpio.cs `Directed`).
- Two Renodes that meet a new model at the same moment: the one whose assembly is not in the cache cannot load its own snapshot ("Parameters did not match"). Compile before a run of several (compile_models).
- A DS18B20 reset during its conversion was never seen on Renode: the part's own release reached the port while the firmware still held the line, and the port then passed no release on. An app that read too early got
  -0.06 C there and 85 C on the other engines (PinParts.cs `Set`). Same fault, three engines: run the twin on one board of each.

## The i.MX RT's eDMA and its PLL registers (2027-01-02, phase 50/03)

- Renode stands in for CCM_ANALOG with a script that gives another value at every read (flipflop.py), so that waiting for a bit ends. NXP's CLOCK_GetPllFreq() then found PLL3 off, Zephyr got 0 Hz as its
  UART clock and never set a rate: the line ran at 1.25 Mbaud. The registers are Simora's now (ImxrtRegs.cs). Other stand-ins of that kind are left: dcdc, wdog2, wdog3.
- A byte access to a register model with `AllowedTranslations` reads the word before it writes: for a FIFO's data register the read takes a byte out. The DMA writes bytes, so the LPUART takes bytes itself.
- NXP's device headers and drivers for reading are in PlatformIO's framework-zephyr (modules/hal/nxp/mcux); DMAMUX sources: fsl_edma_soc.h or the device's `dma_request_source_t`.
- PlatformIO and Zephyr: `board_build.zephyr.cmake_extra_args = -DEXTRA_DTC_OVERLAY_FILE=x.overlay`; without `.zephyr` the line is ignored without a word.
- CCM_CSCDR1's reset value is still not looked up: NXP's SVD files were too big to fetch and name no other source; Zephyr and NXP's SDK set the register themselves.

## Two mistakes that agreed (2027-01-02, phase 51/01)

- Simora's LPI2C model took command 3 of MTDR for STOP, and Verino's backend sent 3: both were written from the same memory, and every I2C scenario of the i.MX RT passed. NXP's header says 2 is STOP and 3 receives
  and discards. NXP's own driver waited for a STOP that never came. A model and the firmware that tests it must not come from one source: run the maker's driver against each model (docs/drivers.md has the STM32 and
  ESP32 ones), and take numbers from the maker's header, by its macros.
- NXP's drivers for the RT1064 build without Zephyr from framework-zephyr's own module folder (`_pio/modules/hal/nxp/mcux/mcux-sdk-ng`); start-up code and linker script are needed (spikes/nxp-sdk).
- The same test for the other units (51/01b): of eight, only LPI2C worked at once with NXP's driver. FlexCAN sent from buffer 0 alone, FlexPWM took INIT and VALx for unsigned numbers (NXP's centre-aligned set-up starts
  below 0), the ADC's calibration never showed COCO0, WDOG1's WRSR read 0: each model knew the one path that Verino's backend takes. SPI with its own chip select, GPT2 and SNVS: 51/01c.
- Where the makers' code already ran against the models: STM32 (ST's HAL) and the ESP32 family (ESP-IDF's drivers): docs/drivers.md; nRF52840: the Arduino core and Zephyr; M031/M032: the samples of Nuvoton's package;
  SAM D21: the Arduino core alone, which leaves out most of SERCOM's interrupts, the DAC's DMA and the event system.
