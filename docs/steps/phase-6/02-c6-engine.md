# Phase 6 / 02 — Which engine runs the ESP32-C6

**Goal:** a measured choice between Espressif's QEMU and esp-emulator; written in DECISIONS.md.

Known (2026-12-22): Verino's `timer` example builds for the C6 unchanged and boots on qemu esp-develop-9.2.2-20261109,
then waits for ever in the SAR ADC calibration (`read_cal_channel`); the machine lists no I2C, LEDC, RMT or TWAI device.
Patches 0001 and 0002 conflict with that tag in 5 files; 0003-0009 not judged. esp-emulator's documents claim ADC, Wi-Fi,
BLE and sleep on the C6 and device models over TCP; it has not been run here, and its binary is said to be closed.

**Measured 2026-12-23, QEMU esp-develop-9.2.2-20261109**
- Our ten patches in order: 0007 and 0010 apply whole; every reject is in four files, esp_gdma.c (1 hunk), esp32_spi.c
  (1), esp32_gpio.c and esp32_gpio.h (reworked there, so about 1100 of our lines have to be carried over by hand).
- The C6 machine has UART, GPIO, GP-SPI, GDMA, timers, eFuse, crypto. It has no I2C, ADC, LEDC, RMT, PCNT or TWAI; for
  the S3 the like (GP-SPI, RMT, LEDC, ADC) took about 1100 lines of patch.

**Read, not run: esp-emulator** (repository at 4e3f2e0, Apache-2.0, but without the emulator's source)
- A separate process (T-003). A TCP device answers I2C and SPI transactions while the firmware waits, and drives pins
  and voltages at a named nanosecond: Simora's models could answer it (T-004).
- `TimeClaim`/`TimeGrant`: the chip runs only as far as granted; with a network attached a run is not repeatable.
- C6 table: I2C, SPI, ADC, LEDC, RMT, PCNT, TWAI, Wi-Fi, BLE and sleep "work". It also lists the S3, C5, H2 and P4.
- The binary did not download here (release files are closed to the session, 403); the owner uploaded release 1.6.0.

**Run 2026-12-23: esp-emulator 1.6.0** (archive checked against SHA256SUMS), Simora's own strict models on its socket

One Verino firmware (IDF 6.1): PWM, SHT4x and 24LC256 on I2C, W25Q32 on SPI, WS2812, input interrupt, ADC, a busy loop.
No engine has been compared with a real C6.

| | esp-emu, C6 | esp-emu, C3 | Simora's QEMU, C3 | QEMU 20261109, C6 |
| --- | --- | --- | --- | --- |
| Reaches `VR_APP` | yes | yes | yes | no, still in start-up after 45 s |
| SHT4x: early read refused, then 23.5 C | yes | yes | yes | - |
| 24LC256: 100 bytes, three refused write cycles | 18.5 ms | 18.6 ms | 16.0 ms | - |
| W25Q32 JEDEC ID, chip select as plain GPIO | EF 40 16 | EF 40 16 | EF 40 16 | - |
| LEDC 1 kHz, 25 % | 1000 / 250 us | not looked at | not looked at | - |
| RMT: WS2812 edges | 300 / 900 ns | not looked at | not looked at | - |
| ADC, 1500 mV on the pin | 1497 mV | 1500 mV | not set | - |
| Two falling edges 50 us apart | 2 interrupts | 2 | not driven | - |
| 1 000 000 turns of a loop | 31.4 ms | 31.4 ms | 163 ms | - |
| Host time for 1 s virtual, core busy | 1.4 s | 1.7 s | 1.1 s | - |

- Time: with `TimeClaim` the chip stops exactly on each grant (400 grants of 10 ms, 0 ns off). Two runs gave the same
  trace byte for byte; grants of 1, 10 and 50 ms gave the same serial output.
- It does not wait for a consumer: 65 to 85 ms of firmware ran before ours was accepted. `--gdb-halt` holds the CPU at its
  reset vector until the claims are in: every run then starts at 1562 ns, before the bootloader.
- An SPI claim must name the clock pad when the firmware drives chip select itself (Verino does). A send and the read
  after it are two requests, so the model's select has to follow the pad.
- It updates itself in the background unless `--config` names a file with `{"autoupdate": false}`.
- Licence: the archive holds the binary alone and no licence text; the repository says Apache-2.0 but has no source.

**Recommendation:** esp-emulator for the C6 and later chips (C5, H2, P4), as a separate process the user installs, never
shipped by Simora; QEMU stays for the ESP32, S3 and C3. QEMU for the C6 would need about 1100 lines of patches carried
over and six devices written.

**Decision:** the owner agreed on 2026-12-23: T-023.

**To do**
- Same firmware on both: boot, UART, GPIO, I2C, SPI, ADC, LEDC, RMT, virtual time, stop and set, speed.
- esp-emulator: licence of the binary, exact time control, whether Simora's models fit its TCP interface (T-003, T-004).
- Cost of moving our patches to the new tag and of the missing C6 devices.

**Done when:** a table of measurements and a decision; no claim taken from documents alone.

**Asks the owner:** downloading and running esp-emulator (a prebuilt binary); depending on a closed engine.

**Out of scope:** the C6 in the workbench.
