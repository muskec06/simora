# S2 plan (draft: items collected while finishing S1; to be ordered at S2 planning)

- [x] **S2-01 RTC sleep in QEMU (ESP32).** Light and deep sleep crash in Espressif's QEMU: ESP-IDF's
  `rtc_sleep_pd` writes the RF front-end registers at 0x3FF5D000, which QEMU does not map
  (LoadStorePIFAddrError, measured with Verino's `examples/sleep`). Needed: those registers as a dummy device,
  RTC_CNTL sleep entry, timer and ext0/GPIO wake-up, a deep-sleep reset that keeps RTC slow memory, and the
  wake-up cause. Then `examples/sleep` gets its scenario (start counter in RTC memory: 1, 2, 3 after timer).
  - Done 2026-11-20 (QEMU patch): RF/baseband regions as unimplemented devices; RTC_CNTL sleep registers
    (SLP_TIMER, STATE0, WAKEUP_STATE, INT_*, DIG_PWC, RTC_MEM CRC); light sleep sets SLP_WAKEUP at the RTC
    alarm, deep sleep resets with DEEPSLEEP_RESET there; RTC time and wake-up cause survive resets; TIMG
    timers and watchdogs stand still while asleep (APB clock off). Fixed on the way: a CPU stalled and
    released before it ran again kept its HALT request and never ran (target/xtensa/helper.c). The CPUs
    are not stalled in sleep (they spin in ESP-IDF's poll), so Simora's stops stay exact (overshoot 2.5 ms
    instead of 3.4 s with stalled CPUs). Verino's `examples/sleep` passes with a twin.
- [x] **S2-01b Pin wake-up.** Done 2026-11-20 (QEMU patch): EXT0 (RTC IO EXT_WAKEUP0 select, level in
  EXT_WAKEUP_CONF), EXT1 (EXT_WAKEUP1 pins, any-high / all-low, EXT_WAKEUP1_STATUS) and GPIO wake-up (light
  sleep: a pin with WAKEUP_ENABLE at its level-interrupt level, reported by the GPIO model on every change). The
  RTC IO registers now keep what is written (RTC_GPIO_IN gives the RTC GPIO levels). Checked when the sleep
  starts and on each pin change; wake 10 us later with that cause. Verino `examples/sleep` has a second scenario
  (`scenario-esp32-button`): the button ends the light sleep (GPIO) and the deep sleep (EXT0), cause "button".
  EXT1 is modelled but no scenario uses it yet.
- [x] **S2-01c Sleep timing.** A 500 ms light sleep measured 529 ms in QEMU; the scenarios allowed 500..649 ms.
  - Done 2026-11-21. Cause found by sampling the vCPUs' PCs from the RTC model: with `-icount` QEMU runs the
    two cores round-robin on one shared instruction counter, each until the next timer deadline or the 100 ms
    kick. ESP-IDF stalls the other core in a busy loop (`esp_ipc_isr_waiting_for_finish_cmd`) around sleep
    entry and exit, so the spinning core used its whole slice while core 0, which it waited for, stood still:
    16 ms before the sleep started and 10 ms after the wake with no instruction run on core 0. QEMU patch
    (`accel/tcg/tcg-accel-ops-rr.c`): under icount the kick comes every 100 us. Measured: light sleep 528 ->
    508 ms, boot to the app 0.7 -> 0.4 s (the same freeze), host time +15 % (20 us gave the same 509 ms for
    twice the host time). The remaining 8 ms is CPU speed: icount shift 5 runs ~31 M instructions per
    virtual second, ~8x slower than a 240 MHz ESP32, so instruction-heavy paths take longer (shift 3: 501 ms
    for 3x host time; a board can set `icount: 3` where timing matters more than run time). The sleep
    scenarios now allow 500..529 ms.
- [x] **S2-02 UDP services.** Done 2026-11-20. slirp forwards only TCP to the runner, so with UDP services two
  QEMU filter-redirectors pass the guest's Ethernet frames through the runner (`services/udp.py`): UDP to a
  service and ARP for its address are answered there, every other frame goes back to slirp. Services: `sntp`
  (10.0.2.100:123, start time from the scenario, runs with virtual time) and `dns` (10.0.2.3:53, listed names or
  every name -> 10.0.2.100, others NXDOMAIN). `spikes/net-esp32` env `qemu_net_sntp`: ESP-IDF's esp_netif_sntp
  with pool.ntp.org gets 09:00:04 at 4.6 s virtual; twin fails at step 3. No fixed host ports, so runs stay
  parallel. Verino C-18b (`vr::net::sync_time`, `examples/net_time`) passes with it.
- [x] **S2-03 RMT model (ESP32).** Done 2026-11-20 (QEMU patch, `hw/misc/simora_esp32_rmt.c`): TX channels
  play their items from RMT RAM in virtual time (APB or REF_TICK / DIV_CNT), end marker -> TX_END, memory wrap
  with TX_LIM -> TX_THR_EVENT (ESP-IDF's ping-pong refill), error when the memory runs out. Edges reach the pins
  whose GPIO matrix output selects RMT_SIG_OUT<ch> (the GPIO model now keeps FUNC_OUT_SEL) with exact times.
  Runner: `expect: {ws2812: {pin, leds: ['#rrggbb', ...]}}` decodes the last frame (pin times now kept to the ns,
  they were rounded to 1 us). `spikes/ws2812`: verino-drivers ws2812, 3 LEDs (72 symbols, wraps), frames exact
  (0.30 / 0.90 us). Open: receive (IR input), carrier (IR output is modelled as plain pulses), continuous mode.
- [x] **S2-05 STM32F4 ADC model (Renode).** `Stm32F4Adc.cs`, step `analog:`; Verino `examples/analog` scenario.
- [x] **S2-06 PWM on STM32 pins.** `expect: {pwm: ...}` from pin edges, board `timer_hz`; needs Renode 1.17.
- [x] **S2-07 STM32 DMA for SPI TX and UART (Renode).** Not modelled in 1.15.3 nor 1.17.0 (Verino tests/renode
  with DMA on: 2/8); a model extension or a patch for Renode.
  - Done 2026-11-20: `engines/Stm32F4Dma.cs` replaces Renode's STM32DMA in the F4 platform copy. Streams move an
    item only when the peripheral asks (read from SPI CR2/SR, USART CR3/SR, ADC1 CR2/SR over the bus), circular
    mode, NDTR, HTIF/TCIF and their IRQs. Verino's tests/renode with DMA on: 8/8 on Renode 1.17 (SPI 32..70 000 B,
    UART receive ring); `DMA=1 sh spikes/renode-stm32/run.sh`. The SPI spike now runs with DMA. On 1.15.3 SPI DMA
    still fails (3/8): Simora needs 1.17 for it.
- [x] **S2-08 STM32 network: W5500 SPI Ethernet model** on Simora's SPI bridge, routed to the scenario services.
  - Done 2026-11-21. `models/w5500.{yaml,py}`: the SPI frame (address, BSB/RWB control byte, data), common
    registers (VERSIONR 04h, PHYCFGR with the cable as input `link`), 8 sockets with TX/RX buffers and their
    pointers, commands OPEN/CONNECT/DISCON/CLOSE/SEND/RECV. TCP CONNECT to a service address opens a host
    connection to that service (other addresses: TIMEOUT); the service's answer lands in the RX buffer when
    the firmware polls RSR/SR/IR (the first poll after a SEND waits up to 0.5 s host time, so a reply comes on
    the same poll in every run). UDP goes to the runner's handler table (`UdpHandlers`, now shared by QEMU's
    frame path) with the part's 8-byte header; a `DhcpServer` comes with the part and hands out slirp's
    addresses (10.0.2.15, gateway 10.0.2.2, DNS 10.0.2.3). A `link: down/up` step pulls the part's cable.
    Checked with Verino C-24: `examples/net_http` on BlackPill (DHCP, HTTP 200, cable out/in, twin fails at
    step 11) and `examples/net_time` (DHCP + DNS + SNTP, `time()`; twin step 4); the ESP32 scenarios of both
    still pass. 6 unit tests (`tests/test_w5500.py`). Not modelled: LISTEN, MACRAW, the INTn pin, timing.
  - MQTT (Verino C-25, 2026-11-21): `examples/net_mqtt` on BlackPill + W5500 against the runner's broker. The
    first run took 213 s wall for 6 s virtual: the model waited for an answer on every RSR poll after a SEND,
    and MQTT QoS 0 publishes get none. The wait now happens once per SEND (16 s).
- [x] **S2-11 W5500 MACRAW for ESP-IDF's driver** (Verino C-26). Done 2026-11-21.
  - Model: socket 0 in MACRAW sends each frame to `services/ethnet.py` and gets frames back in the RX buffer with
    the 2-byte length header, padded to the 60-byte minimum (ESP-IDF's driver rejects shorter ones).
  - EthNet plays slirp: ARP for 10.0.2.x but the device, DHCP and the UDP services through the runner's handler
    table, and a small TCP proxy to the TCP services (no retransmission needed: frames only within the RX buffer
    room and the guest's window; repeated or early segments get the current ACK). Fixed initial sequence numbers.
  - QEMU patch: hardware chip select. ESP-IDF's spi_master drives CS from the SPI unit, so the pin's GPIO level
    never changed and the bridge saw no device. The SPI model now reports each enabled CSx low for the pins whose
    FUNC_OUT_SEL picks its signal, and for the native IO_MUX pin (VSPI GPIO5, HSPI GPIO15) when its MCU_SEL picks
    the SPI function; IO_MUX keeps what is written for that (was an unimplemented device).
  - Runner: QEMU's frame path (UdpNet) only with `network: user`; an Ethernet part brings its own.
  - Checked: Verino `net_mqtt` (MQTT over lwIP sockets) and `net_time` (ESP-IDF's DHCP, DNS, esp_netif_sntp) on
    ESP32 + W5500, twins fail at steps 6 and 2. `tests/test_ethnet.py` (ARP, DHCP, TCP session, reset).
- [x] **S2-12 ESP-NOW for simulated ESP32s** (Verino C-27). Done 2026-11-21. QEMU has no radio: Verino's
  simulation build sends ESP-NOW packets as UDP over QEMU's Ethernet to `services/espnow.py` (10.0.2.100:7700;
  "H" hello, "S" send, "A" ack, "D" data). The runner plays the other devices: unicast to a scenario peer is
  acknowledged, to anyone else not; `send: {espnow: {from, data}}` pushes a packet to the device (new
  `UdpNet.push`: the frame path remembers who last wrote to each service); `expect: {espnow: {to, data}}`.
  Also: QEMU's eFuse was empty, so every simulated ESP32 had MAC 00:00:00:00:00:00; the engine now gives it a
  factory MAC with its CRC (24:0a:c4 and three bytes from the board name, or board `mac:`).
  Checked with Verino `examples/espnow`: broadcast, ping from a peer -> pong delivered, ping from a device out of
  range -> pong not acknowledged; the twin expects that ack and fails at step 8.
- [x] **S2-13 BLE controller model** (Verino C-28). Done 2026-11-21. `services/ble.py`: QEMU's UART1 (second
  `-serial`) to a model on the far end of NimBLE's UART HCI (H4). It answers the host's controller commands
  (reset, versions, buffer sizes, address, event masks, advertising data/enable, data length, read remote
  version and features) and plays a phone: `ble: connect` sends LE Connection Complete, then MTU exchange,
  GATT discovery (services, characteristics, CCCDs) and subscriptions; `send: {ble: {data}}` writes;
  notifications are recorded; `ble: disconnect`. Expectations: advertising name, ready, notify, disconnected.
  Found on the way: ESP-IDF's NimBLE reports CONNECT to the app only after Read Remote Version (command status
  + its own complete event) and the remote features; Host Number Of Completed Packets (host flow control)
  has no answer, and answering it shifted NimBLE's command/answer pairing until it reset and crashed.
  Checked with Verino `examples/ble_uart` (connect, echo, ticks, disconnect, advertising again; twin step 7).
  Not modelled: radio timing, the device as central, extended advertising, pairing, more than one link.
- [x] **S2-14 Watchdogs and reset reasons** (Verino C-29). Done 2026-11-21. ESP32: QEMU's TIMG watchdog
  already runs ESP-IDF's task watchdog; the panic restart and `esp_reset_reason()` (TASK_WDT, then SW) work
  unchanged. STM32F4: Renode's IWDG restarted the machine, but its RCC kept CSR's reset flags as at power-on,
  so firmware could not tell a watchdog or software restart from a power-on. `engines/Stm32Iwdg.cs` replaces
  the IWDG in the stm32f4.repl copy and keeps the reset flags itself (hooks on RCC CSR reads and RMVF, and on
  SCB AIRCR.SYSRESETREQ). New expectation `expect: {uart, absent: true, within}`: no such line for the whole
  time (a fed watchdog must not restart). Verino `examples/watchdog`: feeds, hang, watchdog restart, software
  restart, quiet; both engines, twins fail at step 4 (restart within 0.5 s of the hang; it takes 1 s).
  Not modelled: the window watchdog, IWDG freeze in debug, ESP32's RTC watchdog stages beyond the panic.
- [x] **S2-15 Modbus RTU devices on a UART** (Verino C-30). Done 2026-11-21. `services/serial.py`: a byte link
  between a device UART and a model (QEMU: one more `-serial` socket, UART n = the (n+1)th, gaps get `null`; Renode:
  a server socket terminal on USARTn that the link connects to). `services/modbus.py`: slaves with coil, discrete,
  holding and input tables, function codes 1-6, 15, 16, exceptions 1-3, broadcast, frames by length, CRC errors
  logged and unanswered. Scenario `services: modbus: {uart, devices}`, step `modbus: {device, <table>: {start,
  values}}`, `expect: {modbus: {device, read|write|exception, addr, value}}`; the report lists the events and the
  bytes on the wire (`modbus_wire`). Checked with Verino `examples/modbus` on both engines (twins fail at step 9).
  Found: Renode feeds a socket terminal's bytes into the USART spread over time, not at once (see lessons).
  Not modelled: timing and the 3.5-character silence, parity/framing errors, the runner as a Modbus master.
- [x] **S2-16 SD card model** (Verino C-31). Done 2026-11-21. `models/sdcard.py`: SDHC 64 MiB in SPI mode on the
  SPI bridge (CMD0/8/9/12/13/16/17/18/24/25/55/58/59, ACMD41; CSD 2.0; data CRCs not checked), formatted at reset
  as FAT16 without a partition table, input `present`. The model reads and writes files itself: step `file:
  {device, path, data}` (a configuration the firmware reads), `expect: {file: {device, path, contains|missing}}`
  (what the firmware wrote, 8.3 names, subdirectories). Checked with Verino `examples/sdlog`: ESP-IDF's FatFs on
  ESP32 (QEMU) and Verino's bundled FatFs on BlackPill (Renode) both read CONFIG.TXT and leave the expected
  LOG.CSV; twins fail at step 2. Not modelled: timing, write protection, erase commands, SDSC byte addressing.
- [x] **S2-17 CAN bus** (Verino C-32). Done 2026-11-21. `services/can.py` plays the other nodes (scenario sends,
  replies to a request id, records and checks what the device sends). QEMU: Espressif's TWAI model (SJA1000) was
  there but on no bus; the patch adds `hw/misc/simora_can.c` (a CAN bus client over TCP, port from
  SIMORA_CAN_PORT) and links the TWAI to it, and holds the TWAI's transmit interrupt for one frame time: raised
  inside the command write, it reached ESP-IDF 6's ISR before the driver recorded the frame in flight (assert in
  `_node_isr_main`). Renode: STMCAN was in stm32f4.repl; `engines/CanBridge.cs` connects it to the service and
  hands frames over at the next synchronisation point (from the socket thread they never arrived). Steps
  `send: {can}`, `expect: {can: {id, data}}`, `services: can: {replies: [{when, send}]}` (`when`, since YAML reads
  a bare `on` as true). Checked with Verino `examples/can` on ESP32 and Nucleo-F446RE; twins fail at step 3.
  Not modelled: arbitration, timing, error frames, missing acknowledgements.
- [x] **S2-18 ESP32-S3 on QEMU** (Verino C-33). Done 2026-11-21. `board.machine: esp32s3` (flash image with the
  bootloader at 0x0, 8 MB). Patch, S3 machine: run control and the pin channel; the ESP32 GPIO register model
  in the S3 layout (PCPU_INT 0x5c, PIN0 0x74, FUNC_OUT 0x554, 49 pins, CPU interrupt enable in bit 13) with its
  interrupt wired to the matrix (QEMU left both off); the TWAI on the Simora CAN bus; `simora_esp32s3_sens.c`
  (ESP-IDF 6's start-up ADC calibration polled an unimplemented SENS register forever: stock QEMU hung on every
  Verino S3 build); the S3 watchdog takes WDTCONFIG0 at once (QEMU's timer group waited for the C3's update
  latch, so the task watchdog never fired). Verino watchdog, button, can, settings and net_http pass on
  esp32s3 with twins. Not in QEMU's S3 yet: I2C, SPI2/3, LEDC, RMT, SAR ADC readings.
- [x] **S2-19 ESP32-S3 I2C, SPI and LEDC** (Verino C-33b). Done 2026-11-21. Patch: the ESP32 I2C model in an
  S3 mode (the register map matches; the S3 has 8 command registers and other opcode numbers: RSTART 6,
  WRITE 1, READ 3, STOP 2, END 4) on both controllers with the Simora I2C bridges; `simora_esp32s3_gpspi.c`,
  GP-SPI2/3 masters (command, address and data phases from W0..W15 or the GDMA channel bound to the unit, the
  ESP32 SPI bridge's line protocol, hardware CS through the matrix and GPIO10's IO_MUX function, which is now
  kept as written); `simora_esp32s3_ledc.c`, LEDC with the waveform on the pins in virtual time (an
  unimplemented LEDC read APB_CLK_SEL as 0 and ESP-IDF aborted). Spikes accel (LIS3DH, I2C + interrupt), spi
  (W25Q32 + MCP3008, 4 KiB by DMA) and pwm-hz (`expect: {pwm}` at 1 kHz, 440 Hz, 2 kHz on a shared timer) pass
  on esp32s3 with twins; ESP32 I2C/SPI regressions pass. LEDC is ahead of the ESP32 machine, whose LEDC model
  puts nothing on the pins. Not modelled: dummy cycles and multi-line SPI modes, LEDC phase and fades, I2C
  slave mode. Still missing on the S3: RMT, SAR ADC readings.
- [x] **S2-20 STM32G071 stand-alone on Renode** (Verino C-34). Done 2026-11-21. stm32g0.repl needed three
  fixes before Verino's own G0 clock and peripherals ran: `engines/Stm32G0Rcc.cs` replaces the platform's Python
  RCC stub (it answered PLLCFGR and the enable registers with the clock-switch bits, so HAL computed SYSCLK = 0
  after a PLL start); the IWDG model takes `g0: true` (CSR at 0x60, RMVF bit 23); and a later `gpioPortX` block
  in the platform that links a pin to a timer input replaced that pin's EXTI link, so the copy now keeps both
  (`N -> timer | exti@...`; PA3's interrupt never arrived). The I2C bridge reads ahead only for STM32F1_I2C
  (F1/F4): STM32F7_I2C (G0) asks per byte and held RXNE while bytes were queued, so STOPF never came.
  `SIMORA_RENODE_NOISY="i2c1 exti"` logs every access of those peripherals to renode.log. Verino button,
  watchdog, modbus and the accel, spi and pwm-hz spikes pass on nucleo_g071rb with twins; F4 regressions and
  the G0 CubeMX spike pass.
- [x] **S2-21 STM32F103 stand-alone on Renode** (Verino C-35). Done 2026-11-21. stm32f103.repl as shipped
  cannot run HAL code: the engine's copy drops its start-up block (it downloads an SVD file, no network here,
  and only tags RCC_CR) and adds `engines/Stm32F1Rcc.cs` (ready bits follow the enables, SWS follows SW), the
  IWDG model (`f1: true`: CSR at 0x24, LSI 40 kHz), SPI1/SPI2 (the F4 SPI model, same registers), a flash
  interface that keeps FLASH_ACR (HAL_RCC_ClockConfig read the wait states back and gave up, leaving 8 MHz)
  and the bit-band aliases (the F1 HAL sets PLLON, HSEON and others there; SRAM cut to 64 KiB so the SRAM
  alias fits). Renode's F1 GPIO ignores BSRR on an input pin, which real chips do not: Verino now sets a chip
  select's idle level through ODR on F1. Verino button, watchdog, modbus and the accel, spi and pwm-hz spikes
  pass on bluepill_f103c8 with twins; F4 and G0 regressions pass. Not here yet: the F1 ADC in a scenario
  (CAN: S2-22).
- [x] **S2-24 Channel DMA for F1, G0 and L4** (Verino C-38). Done 2026-11-21. `engines/Stm32ChannelDma.cs` models
  the channel DMA (CCR/CNDTR/CPAR/CMAR per channel, ISR/IFCR, L4 CSELR kept as a register); like the F4 model it
  moves an item only when the peripheral CPAR points at asks, read from its registers (SPI CR2/SR, USART v1 CR3/SR,
  USART v3 CR3/ISR with RDR/TDR), so DMAMUX (G0, plain memory here) and CSELR routing need no model. The generator
  passes each chip's SPI and USART bases and wires the channel interrupts (G0's shared lines through
  CombinedInput). The spi spike (4 KiB read) and modbus (UART receive) pass on generated F103, G071 and L476 with
  twins, and fail with the model removed, so the DMA path is the one tested. Not modelled: priorities, error flags.
- [x] **S2-23 STM32L4 in the generator** (Verino C-37). Done 2026-11-21. Renode has no L4 platform and no L4
  RCC model; the generator's `l4` rules add `engines/Stm32L4Rcc.cs` (MSI on at reset, ready bits follow the
  enables, SWS follows SW, CSR at 0x94 with BORRSTF + PINRSTF), the IWDG with `l4: true`, PWR and FLASH_ACR as
  plain memory (the HAL writes VOS and waits for VOSF = 0, and reads the wait states back), SYSCFG and EXTI as on
  F4, the G0 SPI model, GPIO reset values from RM0351, bit-band aliases. Chips: L476RG, L452RE, L432KC. Verino
  button, watchdog, modbus, can and the accel, spi, pwm-hz spikes pass on a generated L476 with twins; the watchdog
  scenario found a Verino bug (power-on read as brownout: L4 has no POR flag). Not here yet: an L4 ADC model,
  DMA.
- [x] **S2-22 STM32 platforms generated from stm32-data** (Verino C-36). Done 2026-11-21. `simora/stm32gen.py`
  writes a chip's Renode platform from its stm32-data file (kept compact in `simora/chipdata/stm32/`, imported
  with `python -m simora.stm32gen --import`): addresses, IP versions mapped to models (usart v1/v2 STM32_UART,
  v3+ STM32F7_USART; i2c v1/v2; gpio v1 with AFIO; bxCAN STMCAN; timers with their 32-bit ones), interrupt
  numbers, and timer channels to pins from the AF data. A rule set per family (F1, F4, G0) adds Simora's models
  (RCC, IWDG, F4 DMA/PWR/ADC, G0 EXTI) and what the HAL needs to start (FLASH_ACR read back, bit-band aliases,
  GPIO reset values). Everything is wired in its own block, shared NVIC lines through CombinedInput (Renode's
  own files connect two sources straight to one line, last write wins), so the overlay problems of S2-20 do not
  arise. Boards say `platform: stm32:STM32F411CE`; the engine generates the file and loads the family's models.
  All 62 STM32 scenarios moved from the patched copies to generated platforms and pass with their twins;
  F103 gains CAN (Verino can example on bluepill_f103c8), and STM32F401RE was added from data alone (Verino
  button, watchdog, modbus pass). The hand-file path (`platform_copy`) stays for other `.repl` files.
- [x] **S2-09 STM32 flash controller and STOP mode** (Verino C-16b settings, C-20b sleep).
  - Flash: done 2026-11-20. Renode's STM32F4_FlashController erases sectors and the flash takes the HAL's word
    writes (PG/PSIZE are only logged as unhandled), so no Simora model was needed. A software reset
    (NVIC_SystemReset) used to leave the CPU with no vectors: the engine now registers the machine's `reset`
    macro (reload the ELF; the settings sectors keep their data). Verino `examples/settings` passes on BlackPill.
  - STOP mode: done 2026-11-20. Renode's STM32F4_RTC has a WakeupIRQ that stm32f4.repl leaves unconnected: the
    Simora overlay wires it to EXTI line 22 (RTC_WKUP). LSI start, RTC init and prescalers work in Renode's
    models. `spikes/stm32-sleep` (Verino C-20b): timer wake after 500 ms, two button wake-ups through EXTI,
    twin fails at step 5.
  - STANDBY: done 2026-11-21. Renode's STM32_PWR has no low-power modes, so after PDDS + SLEEPDEEP + WFI the next
    SysTick woke the core and `deep()` returned. Simora's PWR model (`engines/Stm32F4Pwr.cs`, replaces it in
    the stm32f4.repl copy): a WFI hook halts the core in STANDBY; the RTC wake-up (WakeupIRQ, also to EXTI 22)
    or a rising PA0 with EWUP sets WUF + SBF and resets the machine (the reset macro reloads the program).
    SBF/WUF/EWUP survive the reset, and so does RTC ISR.WUTF after a timer wake-up (backup domain on the chip;
    Renode resets its RTC model, so the PWR model ORs WUTF into ISR reads until the firmware clears it).
    `spikes/stm32-sleep` goes on into STANDBY: 800 ms by the timer, restart with reason "timer", STANDBY until
    PA0 rises, restart with reason "button"; the twin holds PA0 low and fails at step 14 (STANDBY must last).
    Not modelled: RTC calendar and backup registers over STANDBY, alarm/tamper/timestamp wake-ups.
- [x] **S2-10 More STM32 families in Renode** (G0, L1) for Verino's CubeMX-mode builds. `spikes/families`:
  one app in CubeMX mode (`custom_verino_pins = ioc`, a CubeMX-like `main.c` with USART2 and an EXTI button) on
  Nucleo-G071RB (`stm32g0.repl`) and STM32L-Discovery (`stm32l151.repl`); blink timing (`pwm` on the LED) and two
  button presses pass, twins fail at step 8. New: `engines/Stm32G0Exti.cs` (Renode puts the F4 EXTI on the G0,
  so no GPIO interrupt arrived), the SYSCFG overlay on L1 too, board `systick_hz`. Open: F103 (STM32Cube F1
  package not installed: disk), L4 (no Renode platform), peripherals beyond UART/GPIO/EXTI on these families.
- [ ] **S2-04 Business model decision** (at the end of S2, as planned in S0). Part 1 decided 2026-11-29 (audience, first MCUs, browser simulation): `docs/plan/S3.md`; prices open.
