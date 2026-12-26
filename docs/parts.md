# Parts checked on every board in the simulator

Written by `python3 checks/task_matrix.py --read LOG... --table docs/parts.md` from the logs of a full run; do not edit. Each task is an app
that uses the parts; its checks (docs/evals) are the same on every board. Nothing here was compared with real hardware.

Boards (24): blackpill, blackpill_f401cc, bluepill_f103c8, esp32, esp32c3, esp32c3-mini1, esp32c3-wroom02, esp32c5, esp32c6, esp32s3, esp32s3-wroom1, esp32s3-wroom1-n8, mimxrt1064_evk, nrf52840_dk, nucleo_c071rb, nucleo_f411re, nucleo_f446re, nucleo_f767zi, nucleo_g071rb, nucleo_g474re, nucleo_h743zi, nucleo_l432kc, nucleo_l476rg, xiao_esp32s3.

| Task | Parts | Boards that pass | The others |
|---|---|---:|---|
| amux-scan | amux16 | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| belt-jam | drv8830, led, button | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| card-access | mfrc522, relay | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| encoder-digit | encoder, sevenseg | 20 | esp32c3: not offered; esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| expander-int | mcp23017, led, button | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| fan-tach | fan4, pot | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| keypad-keys | keypad | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| kitchen-scale | hx711 | 19 | esp32c3-wroom02: not run; esp32c5: not offered; esp32c6: not offered; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| lora-sensor | bme280, sx1262, led | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| lte-telemetry | led | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| modbus-meter | none | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| motor-speed | motor, pot, button | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| mux-counter | sevenseg4, button | 19 | esp32c3: not offered; esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run; xiao_esp32s3: not offered |
| responsive-probe | ds18b20, led, button | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| robust-station | sht3x, bme280 | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| room-thermostat | room, sht3x | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| sensor-loss | sht3x, led | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| shift-digit | shift595, button | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| shift-in | shift165 | 19 | esp32c3-wroom02: not run; esp32c5: not offered; esp32c6: not offered; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| stepper-index | stepper, button | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| tank-control | tank | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| thermostat | bme280, relay | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| tm-counter | tm1637, button | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| touch-lamp | ili9341, xpt2046, led | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| two-sensors-mux | tca9548a, sht3x | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
| web-thermometer | w5500, bme280 | 21 | esp32c3-wroom02: not run; esp32s3-wroom1: not run; esp32s3-wroom1-n8: not run |
