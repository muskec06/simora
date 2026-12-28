# Phase 33 — Nuvoton NuMicro, PlatformIO

## Handoff notes

### phase-33/01a — done (b19d736), while phase 31's last full run went on
- `platform: "numicro:M032SE3AE"`: Numicro.cs (`SimoraNumicroSys` holds clocks, locks, pin functions; every unit asks it with `Clocked`, `HasPin`), numicro.py (`part`, `signals`, `generate`).
- Seven of Nuvoton's samples run as they come (UART, GPIO twice, TIMER twice, WDT, PLL), and setup.c with three ways to forget something: ten pairs. Reset values from the manual, Rev 2.02.
- Next step will use: `sysbus.sys Report`, `numicro.signals()`, check.py `_numicro`. Run: `bash scripts/scenarios.sh nuvoton`
- Open: power-down only idles; units without a model keep what is written (docs/limits.md).

### phase-33/01b — done (6909784)
- `simora init app.elf --board NuMaker-M032SE` (or a part number): console, first line, pins (pinscan.py `numicro`), scenario and twin. numicro.py `chip_of`, `BOARDS`.
- Report `clock`: core_hz, pclk0_hz, pclk1_hz. A write to a locked register is a "chip setup" hint (Numicro.cs `Lacks(…, "unlock …")`).
- Next step will use: `init.find` (a PlatformIO project's `board_build.mcu` reaches `board_of`), spikes/nuvoton/build.sh. Run: `python3 checks/init_projects.py --spikes nuvoton`
- Found: Renode could not open an ELF file with a space in its name (folders were mended in 31/04c). Open: the page has no NuMaker board (33/04).

### phase-33/02 — done (98db6d8)
- `pio run -t simulate`: sim/simora_pio.py (written by `simora init`, init.py `PIO_LINK`, `pio_link`) loads simora/pio/simulate.py from where pio.json in the cache folder says. docs/platformio.md
- simora/pio/numicro: PlatformIO platform for the M031 and M032, used as `symlink://`; framework `stddriver` fetches Nuvoton's package by commit. spikes/nuvoton/src: an app of our own, two boards.
- Next step will use: spikes/nuvoton (platformio.ini for our apps, build.sh for Nuvoton's samples). Run: `python3 checks/pio_target.py nuvoton wrong`
- Open: the click in VS Code, the i.MX RT and Windows not tried; no upload; publishing the platform waits for the owner.

### phase-33/03 — done (28d7365)
- Numicro.cs `SimoraNumicroI2c` (I2C0, I2C1; status codes, SI, STO, time-out, `BusHeld`) and `SimoraNumicroSpi` (SPI0, QSPI0 with one line; FIFOs, own select or a GPIO, 8 to 32 bits).
- They tell the parts' bridges mode and rate themselves (`BusHz`, `SpiMode`; SocketI2C.cs and SocketSPI.cs, `Rate "unit"`). Bus names in scenarios: i2c0, i2c1, spi0, qspi0.
- Four of Nuvoton's master samples run as they come (I2C_EEPROM, two I2C masters, SPI_MasterFIFOMode); spikes/nuvoton/bus.c has three parts and one mistake per build: nine new pairs.
- Next step will use: `NOT_YET` in numicro.py (adc, pwm0, bpwm0 ...), check.py `_numicro`. Run: `bash scripts/scenarios.sh nuvoton`
- Open: slaves, SMBus, PDMA, half duplex, dual and quad QSPI (docs/limits.md): the package's two flash samples do not run.

### phase-33/04 — done (094b994)
- Numicro.cs `SimoraNumicroAdc` (all four modes, differential, comparators, calibration, triggers from TIMER and PWM) and `SimoraNumicroPwm` (PWM0/1; `basic`: BPWM0/1; pairs with dead time).
- `analog` steps on PB0..PB15 and `expect: pwm` work. Nuvoton's ADC and PWM samples plus spikes/nuvoton/analog.c: eight new pairs.
- The page: appboards.py `OWN_BOARDS` (chips without a Verino backend, for `simora app --project` only), the board's connectors in hwcatalog.py `BOARD_EXTRA`.
- Run: `bash scripts/scenarios.sh nuvoton`; `python3 checks/own_page.py numaker_m032se`
- Found: Nuvoton's package since c314cbf sets no level at zero and period, so two of its PWM samples make no wave by the manual (docs/lessons.md); not tried on a board.
- Full Actions run 52302349827. The own-page job went red once there, on a wait of 240 s that the power cuts outlasted (f034d2f).

## Steps

| Step | Commit |
| --- | --- |
| 01a the chip | b19d736 |
| 01b start from an ELF file | 6909784 |
| 02 PlatformIO | 98db6d8 |
| 03 I2C and SPI | 28d7365 |
| 04 ADC, PWM, page, gate | 094b994 |
