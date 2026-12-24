# Parts checked on every board in the simulator

Written by `python3 checks/task_matrix.py --read LOG... --table docs/parts.md` from the logs of a full run; do not edit. Each task is an app
that uses the parts; its checks (docs/evals) are the same on every board. Nothing here was compared with real hardware.

Boards (19): blackpill, blackpill_f401cc, bluepill_f103c8, esp32, esp32c3, esp32c3-mini1, esp32c6, esp32s3, mimxrt1064_evk, nrf52840_dk, nucleo_c071rb, nucleo_f411re, nucleo_f446re, nucleo_f767zi, nucleo_g071rb, nucleo_g474re, nucleo_l432kc, nucleo_l476rg, xiao_esp32s3.

| Task | Parts | Boards that pass | The others |
|---|---|---:|---|
| amux-scan | amux16 | 19 |  |
| belt-jam | drv8830, led, button | 19 |  |
| card-access | mfrc522, relay | 19 |  |
| encoder-digit | encoder, sevenseg | 18 | esp32c3: not offered |
| expander-int | mcp23017, led, button | 19 |  |
| fan-tach | fan4, pot | 19 |  |
| keypad-keys | keypad | 19 |  |
| kitchen-scale | hx711 | 18 | esp32c6: not offered |
| lte-telemetry | led | 19 |  |
| modbus-meter | none | 19 |  |
| motor-speed | motor, pot, button | 19 |  |
| mux-counter | sevenseg4, button | 17 | esp32c3: not offered; xiao_esp32s3: not offered |
| responsive-probe | ds18b20, led, button | 19 |  |
| room-thermostat | room, sht3x | 19 |  |
| shift-digit | shift595, button | 19 |  |
| shift-in | shift165 | 18 | esp32c6: not offered |
| stepper-index | stepper, button | 19 |  |
| tank-control | tank | 19 |  |
| thermostat | bme280, relay | 19 |  |
| tm-counter | tm1637, button | 19 |  |
| touch-lamp | ili9341, xpt2046, led | 19 |  |
| two-sensors-mux | tca9548a, sht3x | 19 |  |
| web-thermometer | w5500, bme280 | 19 |  |
