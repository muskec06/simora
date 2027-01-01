# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The workbench's AI assistant (S3-05): turns a request in plain words into a Verino app, parts and a
running simulation, using the same tools a person has in the page.

The model proposes; the tools decide: every build goes through the build base, every session through the
scenario checks, and the model sees their answers (compiler errors, serial output) before it replies.

Providers (MODELS below): Anthropic's Messages API (ANTHROPIC_API_KEY), Moonshot's Kimi API
(MOONSHOT_API_KEY) and OpenRouter (OPENROUTER_API_KEY), the last two in the OpenAI Chat Completions format.
A model is offered when its provider's key is in the environment; keys never reach the page. SIMORA_MODEL
picks the default. Without any key the assistant says so and does nothing else. Tests use ScriptedModel.
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from .signals import label

MAX_OUTPUT = 16000   # output tokens per call: 8000 left reasoning models no room for a tool call
MAX_TURNS = 10          # model calls per user message
API_URL = "https://api.anthropic.com/v1/messages"

SYSTEM = """You are the assistant of Simora's workbench. The user describes a small embedded device; you write
its firmware with Verino and run it on a simulated board, then answer briefly in the user's language.

Verino (C++17, namespace vr, no heap, no exceptions). An app is one file, src/app.cpp:
  #include <verino.h>  and one header per driver, e.g. #include <bme280.h> (class Bme280).
  VR_APP() { ... }  is the entry point; it must never return (loop forever, vr::delay_ms(5) in the loop).
  constexpr vr::I2cBus kI2c{port, sda_pin, scl_pin};  vr::I2c i2c{kI2c};   Driver dev{i2c, address};
  vr::begin(dev) -> bool (call for every driver first; vr::log::error("X missing") when false and go on:
    a driver sets its part up again when it answers later. No vr::log::fatal for a part: it stops the app for good).
  Every read can fail (a cable comes loose): say so with vr::log::warn, keep the rest working, never loop until it answers.
  vr::Pin p{pin, vr::Output | vr::Input | vr::InputPullup};  p.high() p.low() p.toggle() p.write(b) p.read()
  p.on_falling([] { flag = true; });  (keep interrupt handlers tiny: set a volatile flag)
  vr::Pwm pwm{pin, hz};  pwm.set_duty_permille(0..1000)
  vr::Every tick{ms};  if (tick) { ... }   (periodic work without blocking)
  vr::AnalogIn a{pins::POT};  a.read_mv() / a.read_raw() -> std::optional<uint16_t> (mV of 3.3 V, 12-bit raw);
    a pot reads 0..3300 mV over its turn (the first ESP32's ADC reads about 142 mV at 0 V and 3130 mV at 3.3 V: give an
    end stop a margin); an LDR (wired to 3.3 V) reads a higher voltage in brighter light.
  vr::AnalogStream in{pins::MIC, hz};  a signal rather than a level (mains, sound, vibration): samples at an exact rate through DMA, none lost
    while the app works; in.begin() -> vr::Err; in.read(raw, n) -> how many uint16_t came, no waiting; in.to_mv(raw). One stream, and no
    AnalogIn beside it. The ESP32 itself takes 20000 Hz or more, its S3 and C3 611..83000, STM32 any rate.
  vr::Settings cfg{"app"};  (#include <verino_settings.h>, every board) values in the chip's own flash that survive a power cut:
    cfg.get<int32_t>("set").value_or(200), cfg.set("set", v) -> vr::Err. Flash wears out: save once a change has settled, not at every change.
  #include <verino_power.h> (not on the ESP32-C5, C6 and the STM32C0): vr::power::warn(2400, [] { load.low(); }) -> vr::Err warns when the supply falls
    below so many mV (the function runs in the interrupt: keep it tiny); in the loop if (vr::power::fell()) cfg.set("n", n); saves in the milliseconds that are left.
  vr::log::info/warn/error(fmt, ...)  printf-like: %d %u %x %s %c %.Nf only.  vr::millis()
Declare every Verino object (buses, pins, AnalogIn, Pwm, drivers, servers) at file scope in namespace { }:
  Verino begins them before VR_APP. An object made inside VR_APP needs its own begin() (vr::begin(x) for drivers).
  Ws2812<N> strip{pin}; strip.set(i, Rgb{r, g, b}); strip.show();   (ESP32 boards only)
STM32 pins are numbers: port * 16 + n (PA0 = 0, PB7 = 23, PC13 = 45). ESP32 pins are GPIO numbers.
Use the driver's own API exactly: call driver_api(name) before using a driver you have not read. It knows Verino's own headers too:
  driver_api("verino") the core, "settings", "power", "rtos", "watchdog", "sleep", "fs", "can", "espnow", "modbus", "net", "web", "mqtt", "ble".
  On an ESP32 board an app may also include ESP-IDF's own headers (esp_https_ota.h, esp_ota_ops.h, ...).
MQTT (network boards): #include <verino_mqtt.h>; vr::net::Mqtt mqtt; vr::net::Mqtt::Options opt; opt.client_id = "x";
  mqtt.connect("10.0.2.100", 1883, opt) (the session's broker) -> vr::Err; mqtt.subscribe(topic, 1);
  mqtt.on_message(fn) with void fn(const char* topic, const uint8_t* data, size_t n) (data is not NUL-terminated);
  mqtt.publish(topic, text, qos = 0, retain = false); mqtt.poll() in the loop while mqtt.connected(), connect again if not.
Tasks (FreeRTOS, every board): #include <verino_rtos.h>; vr::Queue<uint32_t, 8> q; vr::Task<2048> t{"name", 5, [] { vr::Every tick{100}; for (;;) { if (tick) { ... } vr::delay_ms(5); } }, core};
  (core 0 or 1 on the ESP32 and ESP32-S3, -1 for any). Exact periods need vr::Every: vr::delay_ms(100) lasts 100 ms or more, 110 on an ESP32.
  t.start() in VR_APP; q.send(v) (never waits in an interrupt), q.receive(ms) -> optional; vr::Mutex m; vr::Lock l{m, 100}; vr::Signal s; s.give(), s.wait(ms).
  The app itself runs at priority 1; a higher number runs first. A vr::Uart belongs to one task. One loop with vr::Every is simpler: use tasks when asked.
Modbus RTU master (boards with an RS-485 bus, see board_info): #include <verino_modbus.h>;
  vr::Uart uart{pins::UART_RS485, 9600}; vr::Rs485 bus{uart, pins::RS485_DE}; vr::modbus::Master mb{bus};
  mb.read_input(unit, addr, count, uint16_t* out), read_holding(...), write_register(unit, addr, v), write_coil(unit, addr, on)
  -> vr::Err (Ok, Timeout, Nack). pins.h gets UART_RS485 and RS485_DE when the app includes verino_modbus.h. The meter is set to 9600 baud.
Network: on an ESP32 board vr::net::begin({VR_WIFI_SSID, VR_WIFI_PASSWORD}) (the simulator gives a network, named simora with the password simora-pass, for an
  app that gets them from its user; define both as "" with #ifndef); on an STM32 board add the part {name: eth, model: w5500}, then
  vr::Spi spi{vr::SpiBus{pins::SPI_PORT, pins::SPI_CLK, pins::SPI_MOSI, pins::SPI_MISO}};
  vr::net::begin(vr::net::W5500{spi, pins::ETH_CS}); call vr::net::up() in the loop.
Bluetooth LE (ESP32 boards): #include <verino_ble.h>; vr::ble::begin("name") -> vr::Err in VR_APP, a serial line to a phone (Nordic UART
  Service): vr::ble::read(&c, 1) -> bytes read, vr::ble::print("text\\n"), vr::ble::connected(), vr::ble::on_change([](bool up) { flag = 1; });
  try it with phone(connect), then phone(write). An app may use vr::net too; vr::net::begin again joins another network.
A web page on the device (network boards): #include <verino_net.h>, <verino_web.h> and "web_assets.h";
  vr::net::WebServer web; web.asset("/", web_assets::index_html_type, web_assets::index_html,
  sizeof(web_assets::index_html)); web.on("GET", "/api/x", handler); web.websocket("/ws", on_msg); web.begin(80);
  web.poll() in the loop, web.broadcast(json) for live values. A handler is
  void h(const vr::net::Request& q, vr::net::Response& r) { r.send(200, "application/json", text); };
  q.body is a const char* (NUL-terminated, not a string object) with q.body_len; vr::net::ip() is the address.
  Put the page in build_and_run's web ({"web/index.html": ...}), never in a C string; check it with http("/").

Parts: a sensor chip {name, model, address}; a breakout the user names ("Adafruit BME280") as
{name, module} from list_modules (the module fixes the address, its jumpers allow the others); a simple part
{name, type} with type led, relay, buzzer, servo, fan (PWM on one pin, 25 kHz for a 4-pin fan; duty sets the
speed, 3000 rpm at full), fan4 (a 4-pin fan: pins.h <NAME>_PWM at 25 kHz and <NAME>_TACH, open collector with
the pin's pull-up, two pulses a turn; ESP32 boards only), button, pir, pot, ldr or ntc (a 10 k, beta 3950 thermistor to 3.3 V
over a 10 k resistor to GND: an ADC pin); a DC motor {name, type: "motor",
params: {driver: tb6612|l298n|drv8833}} (pins.h: <NAME>_IN1, _IN2 and _PWM (tb6612) or _EN (l298n); drv8833 has
PWM on IN1/IN2; IN1 high IN2 low is forward); a stepper {name, type: "stepper", params: {driver: a4988|uln2003}}
(a4988: pins.h <NAME>_STEP and _DIR, one rising STEP edge per step, DIR high forward, 200 steps a turn;
uln2003 + 28BYJ-48: <NAME>_IN1.._IN4, half-step coil sequence IN1, IN1+IN2, IN2, ..., 4096 half steps a turn).
Steps faster than the motor's max_pps (default 1000 a second) are lost; a water tank {name, type: "tank"}
(pins.h <NAME>_PUMP: a pump through a relay, high runs it; <NAME>_LEVEL: an ADC input, 0 V empty, 3.3 V full;
the user opens its drain); a joystick {name, type: "joystick"} (pins.h <NAME>_X and _Y: ADC, centre half of
3.3 V; <NAME>_SW to GND, use a pull-up); a rotary encoder {name, type: "encoder"} (<NAME>_A, _B with pull-ups,
idle high, one full quadrature cycle per detent, clockwise A falls first; <NAME>_SW to GND); a 7-segment
digit {name, type: "sevenseg"} (<NAME>_A .. _G and _DP, common cathode: high lights a segment); a 74HC595
{name, type: "shift595", params: {drives: "leds" | "sevenseg"}} (<NAME>_SER, _SRCLK, _RCLK: SRCLK rising shifts SER
into QA, RCLK rising shows the 8 bits; the first bit shifted ends at QH; sevenseg: QA..QG = a..g, QH = dp); a TM1637 display {name, type: "tm1637", params: {digits: 4}} (<NAME>_CLK, _DIO: start = DIO falls with CLK high, stop = DIO rises with CLK high, bytes LSB first read on CLK rising, a ninth clock per byte with DIO let go (vr::OpenDrain, high) for the ACK, which the chip pulls low; 0x40 auto increment, 0xC0 then the digit bytes (bit 0..6 = a..g, bit 7 = point), 0x88 | 0..7 display on with brightness); a 74HC165 {name, type: "shift165"} reading 8 switches A..H (<NAME>_SH_LD and
_CLK out, <NAME>_QH in: SH/LD low loads A..H, then high; QH is H, each CLK rising edge moves the next one up: G .. A;
an input reads 0 while its switch is closed: pull-ups, switches to GND; to test, part_input input "a".."h" 1 closes
one, or "byte" sets all, bit 0 = A); a keypad {name, type: "keypad", params:
{layout: "4x4" | "4x3"}} (<NAME>_R1.._R4 rows, <NAME>_C1.._C4 (or _C3) columns; keys 123A/456B/789C/*0#D, 4x3
without the last column; a held key joins its row and column: read the columns with vr::InputPullup and drive one
row low at a time, the others high; to test, part_input input "7" value 1 holds key 7, 0 lets go); a multiplexed 4-digit display {name, type: "sevenseg4", params: {common:
"cathode"}} (<NAME>_A .. _G, _DP shared segments, <NAME>_D1 .. _D4 the digits' common pins; light one digit at a
time, a few ms each: common cathode lights a segment high and turns a digit on low); a room {name, type: "room"} with a temperature sensor part (pins.h <NAME>_HEATER and
<NAME>_FAN, high runs them; the room sets the sensor's reading; the user sets the outside temperature; a fan
only brings the room toward outside). I/O expanders are chip parts {name, model, address} (I2C: pcf8574, mcp23017, mcp23008,
pca9555, tca9555, pca9685; SPI: mcp23s17 {name, model}, pins.h <NAME>_CS, Mcp23s17(spi, pins::<NAME>_CS, 0));
a simple part on an expander pin names it with "on" instead of taking a board pin: {name: "lamp", type:
"led", on: "io.GPA0"} (mcp23017/mcp23s17 GPA0..7, GPB0..7: pins.h LAMP = 0..15 for the driver's mode/write/read;
mcp23008 GP0..7; pca9555/tca9555 P00..P07, P10..P17, class Pca9555 for both; pcf8574 P0..P7, it only sinks, so
its LED is active low; pca9685 LED0..15 for led, servo or fan with set_pulse_us or duty). "int": true on any of
them but the pca9685 wires its INT (mcp23017/mcp23s17: INTA) to a board pin, pins.h <NAME>_INT: read
it with vr::InputPullup, low means a pin changed; pcf8574/pca9555: reading the port releases it, so compare with
the last value you read (edges, not levels); mcp23017/mcp23s17/mcp23008: interrupt(pin, Irq::Change)
per input, interrupt_output(true, false) so INTA shows port B too, then flags() and captured() (which clears it).
Memory chips that keep their data (I2C, 32 KiB, address 0x50..0x57): model eeprom_24lc256 or mb85rc256v (FRAM, no write
wait), both with #include <eeprom24.h>, class Eeprom24. A contactless card reader (RC522): {name, model:
"mfrc522"} on SPI, pins.h <NAME>_CS, #include <mfrc522.h>, Mfrc522 reader(spi, pins::<NAME>_CS): reader.read() -> optional
Card (hex(buf), size, ==), it finds a card that stays again and again; set_input input "card" value "04A1B2C3" (a 4 or
7 byte UID in hex) puts a card on it, "" takes it away. A PT100 or PT1000 on SPI: {name, model: "max31865"}, #include
<max31865.h>, Max31865 rtd(spi, pins::<NAME>_CS, r0, rref) (100, 430 for a PT100): read() -> optional {temperature_c, resistance_ohm,
fault} (compare fault with Max31865::Fault::None). A 24-bit ADC on SPI: {name, model: "ads1220"}, #include <ads1220.h>, Ads1220
adc(spi, pins::<NAME>_CS, Ads1220::Gain::x1): read_mv(0..3), up to gain x4, and read_diff_mv(Ads1220::Pair::a0a1), up to x128, both
optional float in mV at the pins (2048 mV / gain is full scale). SPI flash, 4 MiB: {name, model: "w25q32"}, #include <w25q.h>, W25q
flash(spi, pins::<NAME>_CS): read(at, value), write(at, value) only where erase(at, n) in whole 4096 byte sectors was. A fuel gauge for a
Li-ion cell on I2C: {name, model: "max17048", address: 0x36}, #include <max17048.h>, Max17048 gauge(i2c): read() -> optional
{voltage_v, charge_pct, rate_pct_h}, none in the first second; set_low_alert(pct), low_battery() -> optional bool, clear_alert(). A LoRa radio (point to point,
not LoRaWAN) on SPI: {name, model: "sx1262"}, pins.h <NAME>_CS, <NAME>_BUSY and <NAME>_DIO1, #include <sx1262.h>, Sx1262 radio(spi,
pins::<NAME>_CS, pins::<NAME>_BUSY, pins::<NAME>_DIO1): send(text) waits until it is out and returns bool, listen() once after begin(),
receive(buf, size) -> optional {size, rssi_dbm, snr_db}, does not wait, no NUL at the end; keep the driver's default settings, the other end
of the link has them (868.1 MHz, SF7). set_input input "packet" with a text sends it to the board; the result shows what the board sent.
Colour displays on SPI: {name, model: "ili9341"} (240x320) or
"st7789" (240x240), pins.h <NAME>_CS and <NAME>_DC, #include <tft.h>, Tft tft(spi, pins::<NAME>_CS, pins::<NAME>_DC,
Tft::Model::ili9341_240x320 or st7789_240x240): fill_rect(x, y, w, h, Tft::rgb565(r, g, b)), fill_screen(color),
draw_rgb565(x, y, w, h, pixels); it has no font. A resistive touch panel over it: {name, model: "xpt2046"} on the same SPI
bus, pins.h <NAME>_CS, #include <xpt2046.h>, Xpt2046 touch(spi, pins::<NAME>_CS): read() -> optional Touch (x, y in
pixels after calibrate()); "int": true wires PENIRQ (pins.h <NAME>_INT, low while touched). The simulated panel on the
ili9341: Xpt2046::Calibration::from({{672, 3424}, {3424, 2048}, {2048, 672}}, {{24, 32}, {216, 160}, {120, 288}}) (raw
points, screen points: three-element arrays), a real one needs its own values. set_input input "pen" value "x,y" in
percent of the screen from the top left ("50,50" is the middle) touches it, "" lifts the pen. A DC motor on an I2C driver chip:
{name, model: "drv8830", address: 0x60} (to 0x68), #include <drv8830.h>, Drv8830 motor(i2c, addr): drive_mv(mv) (482..5060,
negative reverse, 0 coasts), brake(), coast(), faults() -> optional {current, short_circuit, hot, undervoltage; any()},
clear_faults(); a stall (current limit for 275 ms) sets current while the chip goes on driving; "int": true wires FAULTn (pins.h
<NAME>_INT, low on a fault). The simulated motor turns 200 rpm at 5 V; set_input input "load" 0..1 (1 stalls it; its
limit is 0.9 A, which a stalled motor reaches from 4.6 V up: 5 ohm), "short"
or "hot" 1, "vcc" volts. Two chips with the
same fixed address go behind a TCA9548A I2C multiplexer {name: "mux", model: "tca9548a", address: 0x70}: each chip
part gets "mux": "mux.<channel 0..7>" (pins.h <NAME>_CH); call mux.select(pins::<NAME>_CH) (#include <tca9548a.h>)
before begin() and before every read of that chip; with no channel selected nothing answers. An analog multiplexer
{name, type: "amux16"} (CD74HC4067, C0..C15) or "amux8" (74HC4051, 8 channels): pins.h <NAME>_S0.._S3 (_S2) outputs,
S0 the low bit of the channel number, <NAME>_SIG an ADC input (vr::AnalogIn); write the select pins, wait ~20 us, read;
to test, part_input input "c2" value 1.5 puts 1.5 V on C2. Do not choose pins for simple
parts: call wire(board, parts) and use the names of the include/pins.h it returns (#include "pins.h",
pins::LAMP, pins::I2C_SDA, pins::ENV_ADDR). The board's own LED and button are in pins.h too.

Workflow: call board_info for the board (pins, I2C bus, template); list the parts and call wire; write the
whole app; call build_and_run with the app and the same parts; read the serial output it returns. If the
build fails, fix the code and build again. If the output shows a problem, fix it. Use set_input (sensors) or part_input (button 1/0, pir 1/0, pot 0..1, ldr lux) to show the
device reacting (for example a hotter temperature). Keep replies short: what you built, what it shows, what
the user can try in the page (sliders, buttons). Never invent pins: take them from board_info.

Verino is not Arduino; these mistakes cost the most builds in tests:
- vr::Err is an enum class: compare with vr::Err::Ok (never !err or if (err)); begin() of a driver returns bool.
- pin.write(true/false) (vr::High/vr::Low work too), pin.read() -> bool; there is no digitalWrite.
- No printf/snprintf: vr::format(buf, sizeof buf, "%.1f", x) and vr::log::info("...", ...). strtof needs
  #include <cstdlib> (::strtof).
- vr::I2cDevice has write, write_reg, read_reg(reg, buf, n), write_read(w, wn, r, rn) and read.
- pins.h names come from the part names (part eth -> ETH_CS, env -> ENV_ADDR, lamp -> LAMP); a failed build
  lists them in pins_h_names. Read the errors list of a failed build, it has every compiler error.
- The last successful build_and_run is what the user keeps: before you finish, build the complete app with every
  part the request needs, not a smaller test."""

TOOLS = [
    {"name": "board_info", "description": "Pins, I2C bus, pins the page traces, and the starter app of a board.",
     "input_schema": {"type": "object", "properties": {"board": {"type": "string", "enum": ["esp32c3", "esp32", "esp32c5", "esp32c6", "blackpill", "nrf52840_dk"]}},
                      "required": ["board"]}},
    {"name": "list_models", "description": "Sensor and device models Simora simulates (each has a Verino driver of the same name), with their inputs, the inputs' values until they are set (defaults), and what they simulate.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "driver_api", "description": "The header of a Verino driver: its class, constructor and methods. Also Verino's own: verino (the core), settings, power, rtos, watchdog, sleep, fs, can, espnow, modbus, net, web, mqtt, ble.",
     "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "build_and_run", "description": "Builds src/app.cpp for the board and runs it live with the parts on the board's I2C bus. Returns the build result and the first seconds of serial output. Replaces the running session and the code in the user's editor.",
     "input_schema": {"type": "object", "properties": {
         "board": {"type": "string", "enum": ["esp32c3", "esp32", "esp32c5", "esp32c6", "blackpill", "nrf52840_dk"]},
         "app_cpp": {"type": "string"},
         "parts": {"type": "array", "items": {"type": "object", "properties": {
             "name": {"type": "string"}, "model": {"type": "string"}, "module": {"type": "string"},
             "type": {"type": "string", "enum": ["led", "relay", "buzzer", "servo", "fan", "fan4", "button", "pir", "pot", "ldr", "ntc", "motor", "stepper", "tank", "room", "joystick", "encoder", "sevenseg", "shift595", "tm1637", "shift165", "keypad", "sevenseg4", "amux16", "amux8"]},
             "address": {"type": "integer"}, "set": {"type": "object"}, "params": {"type": "object"},
             "on": {"type": "string", "description": "an I/O expander's pin instead of a board pin, e.g. io.GPA0"},
             "int": {"type": "boolean", "description": "an I/O expander, the xpt2046 or the drv8830: wire its INT to a board pin (pins.h <NAME>_INT)"},
             "mux": {"type": "string", "description": "an I2C chip behind a tca9548a part: <mux part>.<channel 0..7>, e.g. mux.2"}},
             "required": ["name"]}},
         "web": {"type": "object", "description": "files the device serves, path -> text, e.g. {\"web/index.html\": \"<!doctype html>...\"}; compressed into include/web_assets.h at build time",
                 "additionalProperties": {"type": "string"}}},
         "required": ["board", "app_cpp", "parts"]}},
    {"name": "list_modules", "description": "Breakout modules users buy (Adafruit BME280, 128x64 OLED, ...): id, chip model, bus, default address and the jumper options; plus a generic breakout per model.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "wire", "description": "Chooses pins for the parts with Verino's pin solver and returns include/pins.h (the names to use in the app) and notes. build_and_run writes the same pins.h.",
     "input_schema": {"type": "object", "properties": {
         "board": {"type": "string", "enum": ["esp32c3", "esp32", "esp32c5", "esp32c6", "blackpill", "nrf52840_dk"]},
         "parts": {"type": "array", "items": {"type": "object"}}}, "required": ["board", "parts"]}},
    {"name": "part_input", "description": "Acts on a simple part in the running session: button or pir 1/0, pot 0..1, ldr lux, ntc temperature in C, motor load 0..1 (of its stall load), tank drain 0..1, room outside temperature in C; a joystick's input x or y -1..1 or press 1/0; an encoder's input turn (detents, negative counter-clockwise) or press 1/0; a keypad's input is the key itself (\"7\", \"#\") with 1 to hold it and 0 to let go; a 74HC165's input a..h with 1 for a closed switch, or byte for all eight (bit 0 = A). Returns the serial output after it and the state of the parts (motors, displays, keypads, shift registers).",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string"}, "value": {"type": "number"},
                                                       "input": {"type": "string", "description": "joystick x, y, press; encoder turn, press; keypad the key (\"5\"); shift165 a..h or byte"}},
                      "required": ["part", "value"]}},
    {"name": "set_input", "description": "Changes a simulated sensor input (for example temperature_c) in the running session; returns the serial output of the next seconds.",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string"}, "input": {"type": "string"},
                                                       "value": {"type": ["number", "string"], "description": "a number; for the mfrc522's card its UID in hex, \"\" takes the card away; for the xpt2046's pen \"x,y\" in percent of the screen, \"\" lifts it; for the sx1262's packet the text"}}, "required": ["part", "input", "value"]}},
    {"name": "follow_signal", "description": "Lets a sensor input, or the voltage at a pot's, LDR's or NTC's pin (in volts, 0 to 3.3), follow a signal in the running session instead of one value: vibration, mains current, a noisy sensor. set_input or part_input ends it. Returns the serial output of the next 2 s.",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string"}, "input": {"type": "string", "description": "the sensor's input, e.g. x_mg; not for a pot, LDR or NTC"},
                                                       "signal": {"type": "object", "description": "{\"sine\": {\"amp\": 1, \"hz\": 50}, \"offset\": 1.5, \"noise\": 0.01}: sine also a list of tones, amp is the peak, noise the RMS value; or a recording: {\"csv\": \"0.1\\n0.2\\n\", \"rate_hz\": 1000, \"scale\": 1, \"repeat\": true}"}}, "required": ["part", "signal"]}},
    {"name": "part_fault", "description": "A bus part (I2C, SPI) that fails in the running session: unplugged (no answer, its power is lost), noisy (one wrong bit in every read), none (plugged in again). Returns the serial output of the next 3 s. Use it to show how the app handles a missing sensor.",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string"}, "mode": {"type": "string", "enum": ["unplugged", "noisy", "none"]}}, "required": ["part", "mode"]}},
    {"name": "power_cycle", "description": "Switches the board off and on in the running session: RAM is lost, flash, EEPROM and card contents stay. Returns the serial output of the next 3 s.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "supply", "description": "The board's supply voltage in the running session, 1.5 to 3.6 V (3.3 before), from now on: brown-out detectors, resets and the ADC follow it; not on the ESP32-C5 and C6. Use it to show that the app saves its data when the supply falls (vr::power::warn): let it fall, then power_cycle. Returns the serial output of the next 3 s.",
     "input_schema": {"type": "object", "properties": {"volts": {"type": "number"}}, "required": ["volts"]}},
    {"name": "offer_update", "description": "An update over the air to the running session (ESP32, ESP32-S3, ESP32-C3; the app uses ESP-IDF's esp_https_ota or esp_ota_ops and vr::net): builds app_cpp, the whole new source, while the old version runs, and lets the session's server at http://10.0.2.100 answer GET path with it. interrupt breaks the first download in the middle: power (off and on), server (stops sending), damaged (one byte changed); the next download is whole. Returns what happened: which version started from which partition, whether the bootloader went back to the old one (went_back), whether the new one marked itself valid (kept), and the serial output.",
     "input_schema": {"type": "object", "properties": {"app_cpp": {"type": "string"}, "path": {"type": "string", "description": "what the app asks for (default /fw.bin)"},
                                                       "interrupt": {"type": "string", "enum": ["none", "power", "server", "damaged"]},
                                                       "wait_s": {"type": "number", "description": "device seconds to watch at most (default 40)"}}, "required": ["app_cpp"]}},
    {"name": "try_failures", "description": "Robustness check of the running app: unplugs and disturbs every I2C and SPI part one after the other, leaves it out at power-up, lets a part hold the I2C bus, and cuts the power three times, and compares the app with its own normal work. Findings: crash, hang, lost (it does not come back when the part does), silent (a warning: nothing tells the user that the part is gone). Use it before you call an app finished that has a part on a bus.",
     "input_schema": {"type": "object", "properties": {"window_s": {"type": "number", "description": "device seconds to watch each time, more than two rounds of the app's slowest regular line (default 4)"}}}},
    {"name": "battery", "description": "What empties the battery: the average current of the running app from now on over some device seconds, estimated from data sheets, and its shares: the chip running, idle, in light and in deep sleep, its radio, and each part by state (display on, sensor measuring), largest first. Take several rounds of the app's rhythm. Low numbers come from sleeping (verino_sleep.h: vr::sleep::light, vr::sleep::deep) in place of vr::delay_ms and from switching parts off between uses. Not on the ESP32-C5, C6 and the i.MX RT.",
     "input_schema": {"type": "object", "properties": {"seconds": {"type": "number", "description": "device seconds to average over, 1 to 120 (default 10)"},
                                                       "mah": {"type": "number", "description": "the battery's capacity: the answer then has the days it lasts"}}}},
    {"name": "memory", "description": "How much of each stack was never used since power-up (FreeRTOS tasks, main, interrupts), least left first, and the heap: bytes in use and what keeps not coming back an hour. Use it when an app restarts or behaves oddly now and then, and after adding a task: vr::Task<StackBytes>. Let the app do its rarest work first, an error path often goes deepest. Not on the ESP32-C5 and C6.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "coverage", "description": "Which functions and lines of the running app have never run since the session started. Use it before you say that an app works: code that never ran is not tested. Think of the input that reaches it (set_input, press, part_fault, mqtt_publish, power_cycle), give it, check the output, and ask again. Not on the ESP32-C5 and C6.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "press", "description": "Presses a button for 0.3 s in the running session: give the button part's name (part), or a pin with no part on it (pin, driven low then high, e.g. the board's own KEY). Returns the serial output after it.",
     "input_schema": {"type": "object", "properties": {"part": {"type": "string"}, "pin": {"type": "string"},
                                                       "bounce_ms": {"type": "number", "description": "contact bounce of a real switch on press and release, e.g. 5 (default 0: clean edges)"}}}},
    {"name": "http", "description": "A browser's request to the web server on the running device (port 80): status and body. Use it to check pages and APIs the app serves.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "method": {"type": "string", "default": "GET"},
                                                       "body": {"type": "string"}}, "required": ["path"]}},
    {"name": "mqtt_publish", "description": "Publish on the session's MQTT broker as another client; returns what the device printed and published in the next 1.5 s.",
     "input_schema": {"type": "object", "properties": {"topic": {"type": "string"}, "payload": {"type": "string"}}, "required": ["topic", "payload"]}},
    {"name": "mqtt_messages", "description": "The broker's last messages (who published what on which topic).",
     "input_schema": {"type": "object", "properties": {"last": {"type": "integer", "default": 20}}}},
    {"name": "phone", "description": "The phone next to a device that uses vr::ble: connect, write (data goes to the serial service, end a line with \\n) or disconnect; returns the serial output and what the phone saw (notifications too) in the next 2 s.",
     "input_schema": {"type": "object", "properties": {"action": {"type": "string", "enum": ["connect", "write", "disconnect"]},
                                                       "data": {"type": "string"}}, "required": ["action"]}},
    {"name": "modem_set", "description": "The mobile network around the LTE modem (when the app uses a Quectel modem): network home, roaming, denied or none (coverage lost: the PDP context drops and the sockets close), sim ready or absent, csq the signal 0..31; returns the next 2 s of serial.",
     "input_schema": {"type": "object", "properties": {"network": {"type": "string", "enum": ["home", "roaming", "denied", "none"]},
                                                       "sim": {"type": "string", "enum": ["ready", "absent"]},
                                                       "csq": {"type": "integer"},
                                                       "drop_flows": {"type": "boolean", "description": "the carrier's NAT forgets the open connections: they stay open in the module but carry nothing, and no URC says so; new connections work"}}}},
    {"name": "modbus_set", "description": "Change the Modbus meter's registers or bits (table input, holding, coils or discrete); returns the next 2 s of serial.",
     "input_schema": {"type": "object", "properties": {"table": {"type": "string"}, "start": {"type": "integer"},
                                                       "values": {"type": "array", "items": {"type": "integer"}}}, "required": ["table", "start", "values"]}},
    {"name": "modbus_read", "description": "Read the Modbus meter's table (e.g. the coils the device wrote).",
     "input_schema": {"type": "object", "properties": {"table": {"type": "string"}, "start": {"type": "integer"}, "count": {"type": "integer"}},
                      "required": ["table"]}},
    {"name": "read_serial", "description": "The last lines the firmware printed.",
     "input_schema": {"type": "object", "properties": {"lines": {"type": "integer"}}}},
]


def driver_header(name: str) -> str:
    root = Path(os.environ.get("VERINO_DRIVERS_DIR", "")) / "drivers"
    if not name.replace("-", "").replace("_", "").isalnum():
        return "error: bad driver name"
    hdrs = sorted((root / name / "src").glob("*.h")) if (root / name).is_dir() else []
    own = {p.stem.removeprefix("verino_"): p for p in sorted((Path(os.environ.get("VERINO_DIR", "")) / "src").glob("verino*.h"))}
    own.pop("native", None)   # the test backend
    if not hdrs:
        if h := own.get(name.removeprefix("verino_")):
            return f"// {h.name}\n{h.read_text()}"[:30000]
        return (f"error: no driver {name!r}; drivers: {', '.join(sorted(p.name for p in root.iterdir() if p.is_dir()))}; "
                f"Verino's own headers: {', '.join(own)}")
    return "\n\n".join(f"// {h.name}\n{h.read_text()}" for h in hdrs)[:12000]


# Models the workbench offers: id -> provider, the provider's model name, and USD per million tokens
# (input, output) from OpenRouter's public list on 2026-12-01 (used for the cost column of evaluations only).
PROVIDERS = {
    "anthropic": {"key": "ANTHROPIC_API_KEY", "kind": "anthropic", "url": API_URL},
    "moonshot": {"key": "MOONSHOT_API_KEY", "kind": "openai", "url": "https://api.moonshot.ai/v1/chat/completions"},
    "openrouter": {"key": "OPENROUTER_API_KEY", "kind": "openai", "url": "https://openrouter.ai/api/v1/chat/completions"},
}
MODELS = {
    "claude-sonnet-5-5": {"provider": "anthropic", "name": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "price": (2, 10)},
    "claude-opus-5-5": {"provider": "anthropic", "name": "claude-opus-5-5", "label": "Claude Opus 5.5", "price": (4, 20)},
    "claude-haiku-5-5": {"provider": "anthropic", "name": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "price": (0.1, 0.5)},
    "kimi-k3": {"provider": "moonshot", "name": "kimi-k3", "label": "Kimi K3", "price": (3, 15)},
    "or:claude-sonnet-5.5": {"provider": "openrouter", "name": "anthropic/claude-sonnet-5.5", "label": "Claude Sonnet 5.5 (OpenRouter)", "price": (2, 10)},
    "or:kimi-k3": {"provider": "openrouter", "name": "moonshotai/kimi-k3", "label": "Kimi K3 (OpenRouter)", "price": (3, 15)},
    "or:kimi-k3.1-pro": {"provider": "openrouter", "name": "moonshotai/kimi-k3.1-pro", "label": "Kimi K3.1 Pro (OpenRouter)", "price": (2, 10)},
    "or:gpt-5.5": {"provider": "openrouter", "name": "openai/gpt-5.5", "label": "GPT-5.5 (OpenRouter)", "price": (5, 30)},
    "or:gemini-3.5-flash": {"provider": "openrouter", "name": "google/gemini-3.5-flash", "label": "Gemini 3.5 Flash (OpenRouter)", "price": (1.5, 9)},
    "or:deepseek-v4-pro": {"provider": "openrouter", "name": "deepseek/deepseek-v4-pro", "label": "DeepSeek V4 Pro (OpenRouter)", "price": (0.89, 1.51)},
    "or:glm-5.3": {"provider": "openrouter", "name": "z-ai/glm-5.3", "label": "GLM-5.3 (OpenRouter)", "price": (0.07, 1.4)},
    "or:qwen4-max": {"provider": "openrouter", "name": "qwen/qwen4-max", "label": "Qwen4 Max (OpenRouter)", "price": (1.43, 4.28)},
    # affordable tool-calling models (OpenRouter list prices on 2026-12-01, USD per million tokens in/out)
    "or:claude-haiku-5.5": {"provider": "openrouter", "name": "anthropic/claude-haiku-5.5", "label": "Claude Haiku 5.5 (OpenRouter)", "price": (0.1, 0.5), "set": "affordable"},
    "or:gpt-6-luna": {"provider": "openrouter", "name": "openai/gpt-6-luna", "label": "GPT-6 Luna (OpenRouter)", "price": (0.1, 0.5), "set": "affordable"},
    "or:deepseek-v4-flash": {"provider": "openrouter", "name": "deepseek/deepseek-v4-flash", "label": "DeepSeek V4 Flash (OpenRouter)", "price": (0.09, 0.18), "set": "affordable"},
    "or:deepseek-v4.1-flash": {"provider": "openrouter", "name": "deepseek/deepseek-v4.1-flash", "label": "DeepSeek V4.1 Flash (OpenRouter)", "price": (0.051, 0.567), "set": "affordable"},
    "or:glm-5.3-flash": {"provider": "openrouter", "name": "z-ai/glm-5.3-flash", "label": "GLM-5.3 Flash (OpenRouter)", "price": (0.036, 0.081), "set": "affordable"},
    "or:qwen3-coder-next": {"provider": "openrouter", "name": "qwen/qwen3-coder-next", "label": "Qwen3 Coder Next (OpenRouter)", "price": (0.12, 0.8), "set": "affordable"},
    "or:qwen3.8-flash": {"provider": "openrouter", "name": "qwen/qwen3.8-flash", "label": "Qwen3.8 Flash (OpenRouter)", "price": (0.15, 0.47), "set": "affordable"},
    "or:minimax-m3": {"provider": "openrouter", "name": "minimax/minimax-m3", "label": "MiniMax M3 (OpenRouter)", "price": (0.3, 1.2), "set": "affordable"},
    "or:mimo-v2.6-flash": {"provider": "openrouter", "name": "xiaomi/mimo-v2.6-flash", "label": "MiMo V2.6 Flash (OpenRouter)", "price": (0.14, 0.28), "set": "affordable"},
}
# The affordable set also takes these two mid-priced models as yardsticks.
for _k in ("or:glm-5.3", "or:deepseek-v4-pro"):
    MODELS[_k]["set"] = "affordable"


# The default when SIMORA_MODEL is not set, from the evaluations (docs/evals/README.md): Haiku 5.5 passed every
# OpenRouter run (66 of 66, 2026-12-02) at about a cent per passed run, Sonnet 5.5 as many at about 13 times the cost.
RECOMMENDED = ["claude-haiku-5-5", "or:claude-haiku-5.5", "claude-sonnet-5-5", "or:claude-sonnet-5.5", "or:glm-5.3"]


def available_models(env=None) -> list:
    """The models whose provider has a key in the environment, in MODELS order."""
    env = os.environ if env is None else env
    return [{"id": k, "label": m["label"], "provider": m["provider"], "price": list(m["price"]), "set": m.get("set"),
             **({"recommended": True} if k == RECOMMENDED[0] or k == RECOMMENDED[1] else {})}
            for k, m in MODELS.items() if env.get(PROVIDERS[m["provider"]]["key"])]


def _post(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=dict(headers, **{"content-type": "application/json"}))
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as ex:
        raise RuntimeError(f"model API answered {ex.code}: {ex.read()[:300].decode(errors='replace')}")



def tools_for(hide=()) -> list:
    """TOOLS without the parameters named "tool.param" in hide: an eval task that asks the model to find a
    behaviour on its own (contact bounce) must not see a tool parameter that names it. The tool still takes the
    parameter, so the task's checks can use it."""
    if not hide:
        return TOOLS
    by = {}
    for h in hide:
        tool, _, param = h.partition(".")
        by.setdefault(tool, set()).add(param)
    names = {t["name"]: t for t in TOOLS}
    for tool, params in by.items():
        props = names.get(tool, {}).get("input_schema", {}).get("properties", {})
        missing = params - set(props)
        if tool not in names or missing:
            raise ValueError(f"hide_params: no {tool}.{', '.join(sorted(missing)) or '?'} in the tools")
    out = []
    for t in TOOLS:
        if t["name"] not in by:
            out.append(t)
            continue
        sch = dict(t["input_schema"])
        sch["properties"] = {k: v for k, v in sch["properties"].items() if k not in by[t["name"]]}
        if "required" in sch:
            sch["required"] = [r for r in sch["required"] if r not in by[t["name"]]]
        out.append(dict(t, input_schema=sch))
    return out

class AnthropicModel:
    def __init__(self, key: str, model: str | None = None, url: str = API_URL):
        self.key, self.model, self.url = key, model or os.environ.get("SIMORA_MODEL", "claude-sonnet-5-5"), url
        self.tools = TOOLS

    def __call__(self, messages: list) -> dict:
        r = _post(self.url, {"model": self.model, "max_tokens": MAX_OUTPUT, "system": SYSTEM, "tools": self.tools, "messages": messages},
                  {"x-api-key": self.key, "anthropic-version": "2023-06-01"})
        u = r.get("usage") or {}
        r["usage"] = {"input": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                      "output": u.get("output_tokens", 0)}
        return r


class OpenAIModel:
    """An OpenAI Chat Completions endpoint (Moonshot, OpenRouter) behind the Anthropic-shaped messages the
    Agent keeps: tool_use blocks become tool_calls, tool_result blocks role "tool" messages. A thinking model's
    reasoning_content is kept in a "reasoning" block and sent back with its turn (Kimi asks for it)."""
    def __init__(self, key: str, model: str, url: str, extra: dict | None = None):
        self.key, self.model, self.url, self.extra = key, model, url, extra or {}
        self.tools = TOOLS

    @staticmethod
    def to_openai(messages: list) -> list:
        out = [{"role": "system", "content": SYSTEM}]
        for m in messages:
            c = m["content"]
            if isinstance(c, str):
                out.append({"role": m["role"], "content": c})
            elif m["role"] == "assistant":
                msg = {"role": "assistant", "content": "".join(b["text"] for b in c if b["type"] == "text") or None}
                calls = [{"id": b["id"], "type": "function", "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {})}}
                         for b in c if b["type"] == "tool_use"]
                if calls:
                    msg["tool_calls"] = calls
                for b in c:
                    if b["type"] == "reasoning":
                        msg["reasoning_content"] = b["text"]
                        if b.get("details"):
                            msg["reasoning_details"] = b["details"]   # OpenRouter: continue the same reasoning
                out.append(msg)
            else:
                for b in c:
                    if b["type"] == "tool_result":
                        out.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": b["content"]})
                    elif b["type"] == "text":
                        out.append({"role": "user", "content": b["text"]})
        return out

    @staticmethod
    def from_openai(r: dict) -> dict:
        msg = (r.get("choices") or [{}])[0].get("message") or {}
        content = []
        reasoning = msg.get("reasoning_content") or msg.get("reasoning")
        if reasoning or msg.get("reasoning_details"):
            content.append({"type": "reasoning", "text": reasoning or "", **({"details": msg["reasoning_details"]} if msg.get("reasoning_details") else {})})
        if msg.get("content"):
            content.append({"type": "text", "text": msg["content"]})
        for tc in msg.get("tool_calls") or []:
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except ValueError:
                args = {"_bad_json": tc["function"].get("arguments")}
            content.append({"type": "tool_use", "id": tc["id"], "name": tc["function"]["name"], "input": args})
        u = r.get("usage") or {}
        usage = {"input": u.get("prompt_tokens", 0), "output": u.get("completion_tokens", 0)}
        if isinstance(u.get("cost"), (int, float)):   # OpenRouter's own charge for this call (USD)
            usage["cost"] = u["cost"]
        finish = (r.get("choices") or [{}])[0].get("finish_reason")
        stop = "tool_use" if msg.get("tool_calls") else "max_tokens" if finish == "length" else "end_turn"
        return {"content": content, "stop_reason": stop, "usage": usage}

    def __call__(self, messages: list) -> dict:
        tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
                 for t in self.tools]
        body = dict({"model": self.model, "max_tokens": MAX_OUTPUT, "messages": self.to_openai(messages), "tools": tools}, **self.extra)
        return self.from_openai(_post(self.url, body, {"Authorization": f"Bearer {self.key}"}))


def make_model(model_id: str, env=None):
    """The model client for a MODELS id, or None when its provider has no key."""
    env = os.environ if env is None else env
    m = MODELS.get(model_id)
    if not m:
        return None
    p = PROVIDERS[m["provider"]]
    key = env.get(p["key"])
    if not key:
        return None
    if p["kind"] == "anthropic":
        client = AnthropicModel(key, m["name"], p["url"])
    else:
        client = OpenAIModel(key, m["name"], p["url"], {"usage": {"include": True}} if m["provider"] == "openrouter" else None)
    client.id = model_id
    return client


class ScriptedModel:
    """Replies from a list (tests): each item is the content list of one assistant message."""
    def __init__(self, script: list):
        self.script, self.seen = list(script), []

    def __call__(self, messages: list) -> dict:
        self.seen.append(json.loads(json.dumps(messages)))
        content = self.script.pop(0)
        return {"content": content, "stop_reason": "tool_use" if any(c["type"] == "tool_use" for c in content) else "end_turn"}


def default_model():
    script = os.environ.get("SIMORA_SCRIPTED_MODEL")   # tests and demos: a JSON list of assistant contents
    if script:
        return ScriptedModel(json.loads(Path(script).read_text()))
    want = os.environ.get("SIMORA_MODEL")
    if want and want in MODELS:
        return make_model(want)
    if want and os.environ.get("ANTHROPIC_API_KEY"):   # an Anthropic model name not in the list
        return AnthropicModel(os.environ["ANTHROPIC_API_KEY"], want)
    avail = {m["id"] for m in available_models()}
    first = next((i for i in RECOMMENDED if i in avail), None) or next(iter(m["id"] for m in available_models()), None)
    return make_model(first) if first else None


class Agent:
    """One conversation. tools: an object with async methods named as TOOLS (the workbench's Bench)."""
    def __init__(self, tools, model, say):
        self.tools, self.model, self.say = tools, model, say   # say(dict): a message to the page
        self.messages = []
        self.stats = {"calls": 0, "input": 0, "output": 0, "tools": 0, "tool_errors": 0, "builds": 0, "build_failures": 0}

    async def ask(self, text: str):
        import asyncio
        if self.model is None:
            self.say({"t": "chat", "role": "assistant", "text":
                      "The assistant needs a model: start `simora app` with ANTHROPIC_API_KEY, MOONSHOT_API_KEY or "
                      "OPENROUTER_API_KEY set (SIMORA_MODEL picks one). Until then, edit the code and press Build & run."})
            return
        self.messages.append({"role": "user", "content": text})
        cut = 0
        for _ in range(MAX_TURNS):
            try:
                reply = await asyncio.to_thread(self.model, self.messages)
            except Exception as ex:
                self.say({"t": "chat", "role": "error", "text": f"model call failed: {ex}"})
                self.messages.pop()
                return
            content = reply.get("content", [])
            u = reply.get("usage") or {}
            self.stats["calls"] += 1
            self.stats["input"] += u.get("input", 0)
            self.stats["output"] += u.get("output", 0)
            if "cost" in u:
                self.stats["cost"] = round(self.stats.get("cost", 0) + u["cost"], 6)
            self.messages.append({"role": "assistant", "content": content})
            for c in content:
                if c["type"] == "text" and c["text"].strip():
                    self.say({"t": "chat", "role": "assistant", "text": c["text"]})
            uses = [c for c in content if c["type"] == "tool_use"]
            if not uses and reply.get("stop_reason") == "max_tokens" and cut < 2:
                # the reply hit the output limit before any tool call (a reasoning model thinking at length):
                # ask it to go on instead of ending the turn. 3 GLM-5.3 eval runs ended this way after one call.
                cut += 1
                self.messages.append({"role": "user", "content": "Your reply was cut off at the output limit. "
                                      "Continue with the next tool call; keep your reasoning shorter."})
                continue
            if not uses:
                return
            results = []
            for u in uses:
                self.say({"t": "chat", "role": "tool", "name": u["name"], "text": _brief(u)})
                self.stats["tools"] += 1
                try:
                    fn = getattr(self.tools, "tool_" + u["name"])
                    out = await fn(**(u.get("input") or {}))
                except Exception as ex:
                    out = f"error: {ex}"
                if u["name"] == "build_and_run":
                    self.stats["builds"] += 1
                    self.stats["build_failures"] += not (isinstance(out, dict) and out.get("ok"))
                if isinstance(out, str) and out.startswith("error"):
                    self.stats["tool_errors"] += 1
                results.append({"type": "tool_result", "tool_use_id": u["id"],
                                "content": out if isinstance(out, str) else json.dumps(out)[:20000]})
            self.messages.append({"role": "user", "content": results})
        self.say({"t": "chat", "role": "error", "text": f"stopped after {MAX_TURNS} steps"})


def _brief(u: dict) -> str:
    a = u.get("input") or {}
    if u["name"] == "build_and_run":
        return f"build and run on {a.get('board')} with {', '.join(p.get('model', '?') for p in a.get('parts', []))}"
    if u["name"] == "set_input":
        return f"{a.get('part')}.{a.get('input')} = {a.get('value')}"
    if u["name"] == "follow_signal":
        s = a.get("signal") if isinstance(a.get("signal"), dict) else {}
        return f"{'.'.join(x for x in (a.get('part'), a.get('input')) if x)} follows " + ("a recording" if "csv" in s else label(s))
    if u["name"] == "offer_update":
        return "a new version" + (f", interrupted: {a['interrupt']}" if a.get("interrupt", "none") != "none" else "")
    if u["name"] == "part_fault":
        return f"{a.get('part')}: {a.get('mode')}"
    return ", ".join(f"{k}={v}" for k, v in a.items()) or u["name"]
