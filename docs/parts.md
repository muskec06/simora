# Parts checked on every board in the simulator

Written by `python3 checks/task_matrix.py --read LOG... --table docs/parts.md` from the logs of a full run; do not edit. Each task is an app
that uses the parts; its checks (docs/evals) are the same on every board. Nothing here was compared with real hardware.

Boards (26): blackpill, blackpill_f401cc, bluepill_f103c8, esp32, esp32c3, esp32c3-mini1, esp32c3-wroom02, esp32c5, esp32c6, esp32s3, esp32s3-wroom1, esp32s3-wroom1-n8, mimxrt1064_evk, nrf52840_dk, nucleo_c071rb, nucleo_f411re, nucleo_f446re, nucleo_f767zi, nucleo_g071rb, nucleo_g474re, nucleo_h743zi, nucleo_l432kc, nucleo_l476rg, numaker_m032se, xiao_esp32s3, zero.

| Task | Parts | Boards that pass | The others |
|---|---|---:|---|
| amux-scan | amux16 | 26 |  |
| belt-jam | drv8830, led, button | 26 |  |
| card-access | mfrc522, relay | 26 |  |
| encoder-digit | encoder, sevenseg | 25 | esp32c3: not offered |
| expander-int | mcp23017, led, button | 26 |  |
| fan-tach | fan4, pot | 26 |  |
| keypad-keys | keypad | 26 |  |
| kitchen-scale | hx711 | 24 | esp32c5: not offered; esp32c6: not offered |
| lora-sensor | bme280, sx1262, led | 26 |  |
| lte-telemetry | led | 26 |  |
| modbus-meter | none | 26 |  |
| motor-speed | motor, pot, button | 26 |  |
| mux-counter | sevenseg4, button | 24 | esp32c3: not offered; xiao_esp32s3: not offered |
| responsive-probe | ds18b20, led, button | 26 |  |
| robust-station | sht3x, bme280 | 26 |  |
| room-thermostat | room, sht3x | 26 |  |
| sensor-loss | sht3x, led | 26 |  |
| shift-digit | shift595, button | 26 |  |
| shift-in | shift165 | 24 | esp32c5: not offered; esp32c6: not offered |
| stepper-index | stepper, button | 26 |  |
| tank-control | tank | 26 |  |
| thermostat | bme280, relay | 26 |  |
| tm-counter | tm1637, button | 26 |  |
| touch-lamp | ili9341, xpt2046, led | 26 |  |
| two-sensors-mux | tca9548a, sht3x | 26 |  |
| web-thermometer | w5500, bme280 | 26 |  |
