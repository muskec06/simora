# Phase 8 — history

Strict chip setup, loose ends (T-025).

## Steps

| Step | State | Commit |
| --- | --- | --- |
| [01-stm32-bus-setup](../steps/phase-8/01-stm32-bus-setup.md) | done | 941dc3c |
| [02-rt1064-pads](../steps/phase-8/02-rt1064-pads.md) | done | 8ca2169 |
| [03-nrf52840-psel](../steps/phase-8/03-nrf52840-psel.md) | done | 2524284 |
| [04-stm32-more-units](../steps/phase-8/04-stm32-more-units.md) | done | 7b0714a |
| [04b-stm32f767-setup](../steps/phase-8/04b-stm32f767-setup.md) | done | 981c60e |
| [05-esp32-pins](../steps/phase-8/05-esp32-pins.md) | done | 2291507 |
| [06-loose-ends](../steps/phase-8/06-loose-ends.md) | done | d199fc5 |

## Older handoff notes

### phase-8/01-stm32-bus-setup — done (941dc3c)
- What exists: `simora/engines/ChipSetup.cs` (`Missing(needs)`), `Needs(bus, text)` on SocketI2C.cs and SocketSPI.cs,
  `stm32gen.bus_needs(chip, bus)`, `Renode.setup_faults()` (the hint), Stm32F1Afio.cs, spike chip-setup (six lines).
- Next step will use: the needs format `label:addr,mask,value&...|...;...` (header of ChipSetup.cs).
- Run: `bash scripts/scenarios.sh chip-setup`; full set in Actions run 51382214087: 538 of 538 pairs.
- Decision: T-025 (on by default, `lenient: true` turns it off).
- Open: the docs/models.md header is not covered by a test; `models --markdown` prints the table only.

### phase-8/02-rt1064-pads — done (8ca2169)
- What exists: `simora/imxrtgen.py` (`bus_needs("lpi2c1")`), ImxrtRegs.cs (IOMUXC and CCGR read back), chipdata/nxp, chip-setup on
  the RT1064. Verino note 0026: `pad_route()` in mcuxpresso.cpp, tables in mcuxpresso_pads.h.
- Next step will use: `needs(bus, bridge)` in renode.py (one branch per family), ChipSetup.cs.
- Run: `bash scripts/scenarios.sh chip-setup`; all 27 RT1064 pairs ran here, today's firmware without pads failed first.
- Open: LPUART, PWM, CAN, ADC and GPIO pads are written by Verino but not checked by Simora; the clock tree is assumed.

### phase-8/04-stm32-more-units — done (7b0714a)
- What exists: ClockGate.cs (`stm32gen.clock_gates`), UartPins.cs (in front of the console and the service UARTs), `AnalogPins` on both
  ADC models (`stm32gen.analog_pins`), `Renode._strict_stm32`; chip-setup stages GPIO, ADC, UART, PWM and a hibernated pair;
  `absent` for pwm expectations; `compile_models` before scenarios.sh runs several engines.
- Measured first: all but PWM passed before, on six lines.
- Run: `bash scripts/scenarios.sh chip-setup`.
- Full set: Actions run 51407357955, 535 of 541 pairs; the six others were chip-setup twins that failed where they should, but whose
  first comment line named the old step number. Corrected, and all ten chip-setup pairs ran again here.

### phase-8/03-nrf52840-psel — done (2524284)
- What exists: `Strict`, `Lacks()` and the GPIO direction check in NrfSerial.cs, `Strict` in NrfUart.cs, chip-setup on the nRF52840.
- Measured first: ENABLE and PSEL.SCL/SCK were already enforced; only SCK's GPIO direction got through. TWIM and UARTE pins are not
  checked in GPIO, as Nordic demands those settings only while the unit is off.
- Next step will use: chip-setup's `NO_SCL()`-style macros (one block per family) and `Renode.setup_faults()`.
- Run: `bash scripts/scenarios.sh chip-setup`.
- Full set: Actions run 51398028694, every pair ok.

### phase-8/04b-stm32f767-setup — done (981c60e)
- What exists: chipdata/stm32/STM32F767ZI.json, `stm32gen.HAND_CHIPS` (hand-written platform → chip data for its setup checks),
  env nucleo_f767zi in chip-setup. The hand-written platform stays; `chips()` lists generated ones only.
- Measured first: with the checks off all six mistakes pass on the F767 (I2C, SPI, GPIO, UART); PWM routing was right.
- Next step will use: nothing from here; 05 is QEMU.
- Run: `bash scripts/scenarios.sh chip-setup i2c-env spi-thermo net_mqtt` (the four F767 pairs ran here).
- Open: the F767 platform has no ADC model, so no analog pin check.

### phase-8/05-esp32-pins — done (2291507)
- What exists: QEMU patch 0012 (`esp32_gpio_lacks`), `Qemu.setup_faults()`, chip-setup on the ESP32, S3 and C3; `lenient: true` turns it off.
- Measured first: I2C and SPI worked with SCL, SDA, SCK or MOSI on no pin, GPIO34 could be driven; HSPI's own chip select did not work.
- Forgiven still: I2C without pull-ups (docs/limits.md, with what is not checked).
- Run: `bash scripts/scenarios.sh chip-setup`. Full set: Actions run 51423864077, 545 pairs, 0 failed.

### phase-8/06-loose-ends — done (d199fc5)
- net_time: SNTP's random wait can put its line in the slice of the line before; `new: false` (verino 259f70e). gpio-dht: the driver released
  the line with interrupts on; fixed (verino-drivers fe449dc), 9 of 1000 reads failed, now 0.
- What exists: 24 more F767 pairs, hc165, keypad, tca9548a and tm1637 on the L476 and F767; `keep_exti`, F7 USARTs in Stm32F4Dma.cs;
  `models_ready` (renode.py) for servers; the driver matrix asks for the C6, L4, F7 and nRF52840 too.
- Run: `python3 checks/driver_evidence.py matrix`
- Full set: Actions run 51435474011, 568 pairs, 0 failed.
