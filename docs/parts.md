# Parts checked on every board in the simulator

Written by `python3 checks/task_matrix.py --read LOG... --table docs/parts.md` from the logs of a full run; do not edit. Each task is an app
that uses the parts; its checks (docs/evals) are the same on every board. Nothing here was compared with real hardware.

Boards (21): blackpill, blackpill_f401cc, bluepill_f103c8, esp32, esp32c3, esp32c3-mini1, esp32c5, esp32c6, esp32s3, mimxrt1064_evk, nrf52840_dk, nucleo_c071rb, nucleo_f411re, nucleo_f446re, nucleo_f767zi, nucleo_g071rb, nucleo_g474re, nucleo_h743zi, nucleo_l432kc, nucleo_l476rg, xiao_esp32s3.

| Task | Parts | Boards that pass | The others |
|---|---|---:|---|
| amux-scan | amux16 | 21 |  |
| belt-jam | drv8830, led, button | 21 |  |
| card-access | mfrc522, relay | 21 |  |
| encoder-digit | encoder, sevenseg | 20 | esp32c3: not offered |
| expander-int | mcp23017, led, button | 21 |  |
| fan-tach | fan4, pot | 21 |  |
| keypad-keys | keypad | 21 |  |
| kitchen-scale | hx711 | 19 | esp32c5: not offered; esp32c6: not offered |
| lora-sensor | bme280, sx1262, led | 21 |  |
| lte-telemetry | led | 21 |  |
| modbus-meter | none | 21 |  |
| motor-speed | motor, pot, button | 21 |  |
| mux-counter | sevenseg4, button | 19 | esp32c3: not offered; xiao_esp32s3: not offered |
| responsive-probe | ds18b20, led, button | 21 |  |
| robust-station | sht3x, bme280 | 21 |  |
| room-thermostat | room, sht3x | 21 |  |
| sensor-loss | sht3x, led | 21 |  |
| shift-digit | shift595, button | 21 |  |
| shift-in | shift165 | 19 | esp32c5: not offered; esp32c6: not offered |
| stepper-index | stepper, button | 21 |  |
| tank-control | tank | 21 |  |
| thermostat | bme280, relay | 21 |  |
| tm-counter | tm1637, button | 21 |  |
| touch-lamp | ili9341, xpt2046, led | 21 |  |
| two-sensors-mux | tca9548a, sht3x | 21 |  |
| web-thermometer | w5500, bme280 | 21 |  |
