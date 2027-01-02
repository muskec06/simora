# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes platformio.ini and the scenarios of this spike: python3 spikes/libraries/gen.py. LIBS is also what checks/libraries.py judges one by one."""
import re
from pathlib import Path

import yaml

HERE = Path(__file__).parent
BOARDS = {"blackpill": ("ststm32@20.1.0", "blackpill_f411ce", "platform: stm32:STM32F411CE\n  uart: usart1\n  hse_hz: 25000000", "renode", "i2c1", "STM32F411"),
          "esp32c3": ("espressif32@9.0.0", "esp32-c3-devkitm-1", "machine: esp32c3", "qemu", "i2c0", "ESP32-C3")}
# The pins of the sketches' P0 to P10 (src/lib.h holds the same list) and the SPI bus, for <p0>, <spi> in what follows
PINS = {"blackpill": ("spi1", "PA4 PB0 PB1 PB10 PB12 PB13 PB14 PB15 PA8 PB3 PB4".split()),
        "esp32c3": ("spi2", [f"GPIO{n}" for n in (7, 3, 2, 1, 0, 10, 8, 9, 4, 5, 6)])}   # P8 to P10 are the SPI pins: only for a sketch without SPI
UART = {"blackpill": "2", "esp32c3": "1"}   # for <uart>
SERVICES = {"radio": "  lora: {frequency_hz: 868100000, sf: 7, bw_khz: 125}", "net": "  mqtt: {}"}   # beside those of the libraries themselves
# What the libraries want told when they are built
FLAGS = {("blackpill", "tft"): "-DUSER_SETUP_LOADED -DST7789_DRIVER -DTFT_WIDTH=240 -DTFT_HEIGHT=320 -DLOAD_GLCD -DSPI_FREQUENCY=20000000 "
                               "-DSTM32 -DTFT_CS=PA4 -DTFT_DC=PB0 -DTFT_RST=PB1 -DTFT_MOSI=PA7 -DTFT_MISO=PA6 -DTFT_SCLK=PA5"}
# What does not run yet, and why: not expected by the scenarios, told in docs/libraries.md
GAPS = {("blackpill", "ili9341"): "does not build with STM32duino 3, which has no wiring_private.h any more",
        ("blackpill", "st7789"): "does not build with STM32duino 3, which has no wiring_private.h any more",
        ("blackpill", "fastled"): "does not build with STM32duino 3 (an ambiguous call in its own timer code)",
        ("blackpill", "encoder"): "does not build: 'Interrupts are unknown for this board' (its interrupt_pins.h)",
        **{("blackpill", n): "needs a network: Arduino's Ethernet library holds a GPL/LGPL file, so it was not taken; on the C3 the core's own ETH class drives the W5500"
           for n in ("pubsubclient", "mqtt-256dpi", "arduinohttpclient", "arduinojson")},
        ("esp32c3", "w25q32"): "on an ESP32 it reaches the chip's own flash only, whatever transport it is given",
        ("esp32c3", "tft-espi"): "writes to address 10h on Arduino-ESP32 3 (its SPI_PORT is the new number, its register macro takes the old one); a chip stops there too"}
WRONG = {"sensors": "bmp280", "motion": "lis3dh", "chips": "pcf8574", "more": "mpu6050-i2cdevlib",
         "analog": "max31855", "cards": "mfrc522", "screens": ("ili9341", "w25q32"), "radio": "sx1262", "pins": "dht22", "tft": "tft-espi", "leds": "fastled", "gps": "gps", "modbus": "modbusmaster", "hands": "bounce2", "net": "arduinojson"}   # whose inputs the committed twin changes
AIR = "temperature_c: {t}, humidity_pct: {h}"
IMU = "ax_mg: {x}, ay_mg: 0, az_mg: {z}, gx_dps: 0, gy_dps: {g}, gz_dps: 0"


def ms2(mg):
    return near(mg * 9.80665 / 1000, 1, 0.05)


def near(x, digits, tolerance):
    """A pattern for the numbers that print with so many digits and lie within the tolerance of x."""
    step = 10 ** -digits
    n = range(round((x - tolerance) / step), round((x + tolerance) / step) + 1)
    return "(" + "|".join(dict.fromkeys(f"{k * step:.{digits}f}".replace(".", r"\.").replace("-0\\.0", "0\\.0") for k in n)) + ")"


class Lib:
    """One library: its line, its package in the registry, the part (model, I2C address or wires, inputs, other inputs; "service": the line of a service, {} are inputs), what it prints for given inputs, further steps."""

    def __init__(self, name, package, model, address, sets, good, other, says, steps=(), what="", other_steps=()):
        self.name, self.package, self.model, self.address, self.sets, self.good, self.other, self.says, self.steps, self.what, self.other_steps = (
            name, package, model, address, sets, good, other, says, steps, what, other_steps)

        self.part_name = re.sub(r"^(?=\d)", "ic", name.replace("-", "_"))

    def part(self, bus, values):
        given = f", set: {{{self.sets.format(**values)}}}" if self.sets else ""
        wires = self.address if isinstance(self.address, str) else f"bus: {bus}, address: 0x{self.address:02X}"
        return f"{{name: {self.part_name}, model: {self.model}, {wires}{given}}}"

    def expects(self):
        line = f"{{uart: '^LIB {self.name}{self.says(**self.good)}$', within: 12s, new: false}}"
        return [*self.steps, line] if re.search("i2c:|lora:|drive:|mqtt:", "".join(self.steps)) else [line, *self.steps]   # a write comes before the line that reports it


def pins(a, b):
    return f" {a:d} {b:d}"


AIR_A, AIR_B = dict(t=23.5, h=40), dict(t=-7.5, h=71)
PANEL = yaml.safe_load((HERE.parents[1] / "models" / "xpt2046.yaml").read_text())["panel"]
IMU_A, IMU_B = dict(x=250, z=900, g=100), dict(x=-500, z=-250, g=-45)


def air(t, h):
    return f" {near(t, 1, 0.1)} {near(h, 1, 0.1)}"


def motion(x, z, g):
    return f" {ms2(x)} {ms2(z)} {near(g, 0, 0.4)}"


def pen(x, y):
    """The library's rotation 1: its x is the plate Y, its y the plate X, 12 bits; the plates hold the picture as models/xpt2046.yaml tells."""
    plate = [lo + (hi - lo) * p / 100 for (lo, hi), p in ((PANEL["y"], y), (PANEL["x"], x))]
    return "".join(f" {near(4096 * p, 0, 3)}" for p in plate)


def lit(name, n, region="[20, 20, 40, 40]"):
    return f"{{display: {{device: {name}, powered: true, lit: {{min: {n}, max: {n}}}, region: {region}}}, within: 3s}}"


SKETCHES = {
    "sensors": [
        Lib("bmp280", "adafruit/Adafruit BMP280 Library@3.0.0", "bmp280", 0x77, "temperature_c: {t}, pressure_pa: {p}", dict(t=23.5, p=100000), dict(t=5, p=95000),
            lambda t, p: f" {near(t, 1, 0.1)} {near(p / 100, 0, 0.4)}", what="temperature and pressure"),
        Lib("sht31", "adafruit/Adafruit SHT31 Library@2.2.2", "sht3x", 0x44, AIR, AIR_A, AIR_B, air, what="temperature and humidity"),
        Lib("aht20", "adafruit/Adafruit AHTX0@2.0.6", "aht20", 0x38, AIR, AIR_A, AIR_B, air, what="temperature and humidity"),
        Lib("bh1750", "claws/BH1750@1.3.0", "bh1750", 0x23, "lux: {lux}", dict(lux=300), dict(lux=900), lambda lux: f" {near(lux, 0, 1)}", what="one measurement"),
        Lib("ina219", "adafruit/Adafruit INA219@1.2.3", "ina219", 0x40, "bus_v: {v}, shunt_mv: {m}", dict(v=12, m=25), dict(v=5, m=-10),
            lambda v, m: f" {near(v, 2, 0.01)} {near(m, 2, 0.01)} {near(m / 0.1, 1, 0.5)}", what="voltage, shunt, current for its 0.1 ohm"),
        Lib("ina226", "robtillaart/INA226@0.6.6", "ina226", 0x41, "bus_v: {v}, shunt_mv: {m}", dict(v=12, m=25), dict(v=5, m=-10),
            lambda v, m: f" {near(v, 2, 0.01)} {near(m, 2, 0.01)} {near(m / 0.05, 1, 0.5)}", what="voltage, shunt, current for 0.05 ohm"),
        Lib("ads1115", "adafruit/Adafruit ADS1X15@2.6.2", "ads1115", 0x48, "ain0_mv: {a}, ain1_mv: {b}, ain3_mv: {c}", dict(a=1650, b=400, c=3000), dict(a=200, b=900, c=1000),
            lambda a, b, c: f" {near(a / 1000, 3, 0.001)} {near(c / 1000, 3, 0.001)} {near((a - b) / 1000, 3, 0.001)}", what="two single-ended, one differential"),
        Lib("max17048", "adafruit/Adafruit MAX1704X@1.0.3", "max17048", 0x36, "cell_v: {v}, soc_pct: {s}", dict(v=3.9, s=72), dict(v=3.5, s=12),
            lambda v, s: f" {near(v, 2, 0.01)} {near(s, 0, 0.4)}", what="cell voltage and charge"),
        Lib("mpu9250", "hideakitai/MPU9250@0.4.8", "mpu9250", 0x68, IMU + ", mx_ut: {m}, mz_ut: -40", dict(IMU_A, m=25), dict(IMU_B, m=-8),
            lambda x, z, g, m: f" {near(x / 1000, 2, 0.01)} {near(z / 1000, 2, 0.01)} {near(g, 0, 0.4)} {near(10 * m, 0, 1)} {near(-400, 0, 1)}", what="acceleration, rotation, magnetic field"),
        Lib("scd4x-sensirion", "sensirion/Sensirion I2C SCD4x@1.1.0", "scd4x", 0x62, "co2_ppm: {c}, " + AIR, dict(AIR_A, c=800), dict(AIR_B, c=1900),
            lambda t, h, c: f" {c}{air(t, h)}", what="CO2, temperature, humidity; periodic mode")],
    "motion": [
        Lib("mpu6050-adafruit", "adafruit/Adafruit MPU6050@2.2.9", "mpu6050", 0x69, IMU + ", temperature_c: 31", IMU_A, IMU_B,
            lambda x, z, g: motion(x, z, g) + " 31", what="acceleration, rotation, temperature"),
        Lib("lis3dh", "adafruit/Adafruit LIS3DH@1.3.0", "lis3dh", 0x18, "x_mg: {x}, y_mg: 0, z_mg: {z}", dict(x=250, z=900), dict(x=-500, z=-250),
            lambda x, z: f" {near(x * 9.80665 / 1000, 1, 0.1)} {near(z * 9.80665 / 1000, 1, 0.1)}", what="acceleration"),
        Lib("lsm6dso", "adafruit/Adafruit LSM6DS@4.7.4", "lsm6dso", 0x6A, IMU, IMU_A, IMU_B, motion, what="acceleration and rotation (class `Adafruit_LSM6DSOX`)"),
        Lib("sht4x", "adafruit/Adafruit SHT4x Library@1.0.5", "sht4x", 0x44, AIR, AIR_A, AIR_B, air, what="temperature and humidity"),
        Lib("ds3231", "adafruit/RTClib@2.1.4", "ds3231", 0x68, "temperature_c: {t}", dict(t=21.25), dict(t=-3.5),
            lambda t: rf" lost 2028-02-29 00:00:01 {near(t, 2, 0)}", what="lost power, set, three seconds over the end of a 28 February, temperature"),
        Lib("vl53l0x-pololu", "pololu/VL53L0X@1.3.1", "vl53l0x", 0x29, "distance_mm: {d}", dict(d=412), dict(d=150), lambda d: f" {d} {d}", what="one range, then continuous"),
        Lib("scd4x-sparkfun", "sparkfun/SparkFun SCD4x Arduino Library@1.1.2", "scd4x", 0x62, "co2_ppm: {c}, " + AIR, dict(AIR_A, c=800), dict(AIR_B, c=1900),
            lambda t, h, c: f" {c}{air(t, h)}", what="CO2, temperature, humidity; periodic mode")],
    "chips": [
        Lib("mcp23017", "adafruit/Adafruit MCP23017 Arduino Library@2.3.2", "mcp23017", 0x20, "gpa: 0, gpb: 0x{p:02X}", dict(p=0xFE), dict(p=0xFD), lambda p: pins(p & 1, p >> 1 & 1),
            ["{i2c: {device: mcp23017, write: [0x12, 0x01]}, within: 3s}"], "a pin set, two read"),
        Lib("mcp23008", "adafruit/Adafruit MCP23017 Arduino Library@2.3.2", "mcp23008", 0x21, "gp: 0x{p:02X}", dict(p=0xBF), dict(p=0x7F), lambda p: pins(p >> 6 & 1, p >> 7),
            what="a pin set, two read"),
        Lib("pcf8574", "robtillaart/PCF8574@0.4.6", "pcf8574", 0x22, "pins: 0x{p:02X}", dict(p=0xBF), dict(p=0x7F), lambda p: pins(p >> 6 & 1, p >> 7), what="the port written, two pins read"),
        Lib("tca9555", "robtillaart/TCA9555@0.4.4", "tca9555", 0x24, "port1: 0x{p:02X}", dict(p=0xBF), dict(p=0x7F), lambda p: pins(p >> 6 & 1, p >> 7), what="a pin set, two read"),
        Lib("tca9548a", "robtillaart/TCA9548@0.3.2", "tca9548a", 0x70, "", {}, {}, lambda: " 0 1 0", what="a part behind one of its channels"),
        Lib("mcp4725", "adafruit/Adafruit MCP4725@2.0.2", "mcp4725", 0x60, "", {}, {}, lambda: " set", ["{i2c: {device: mcp4725, write: [0x40, 0x80, 0x00]}, within: 3s}"], "half of the scale"),
        Lib("pca9685", "adafruit/Adafruit PWM Servo Driver Library@3.0.3", "pca9685", 0x42, "", {}, {}, lambda: " 307",
            ["{i2c: {device: pca9685, write: [0x16, 0x00, 0x00, 0x33, 0x01]}, within: 3s}"], "50 Hz, a servo in the middle"),
        Lib("24lc256", "robtillaart/I2C_EEPROM@1.9.4", "eeprom_24lc256", 0x50, "", {}, {}, lambda: " 0 0 7", what="100 bytes over two page ends, read back"),
        Lib("mb85rc256v", "adafruit/Adafruit FRAM I2C@2.0.3", "mb85rc256v", 0x51, "", {}, {}, lambda: " 0 185", what="16 bytes at the end, read back"),
        Lib("lcd1602", "mathertel/LiquidCrystal_PCF8574@2.3.0", "lcd1602", 0x27, "", {}, {}, lambda: " written",
            [r'{display: {device: lcd1602, backlight: true, text: "^Hello, Simora!  \\n   line two"}, within: 3s}'], "two lines of text",
            other_steps=['{display: {device: lcd1602, text: "^Hello, nobody!"}, within: 1s}']),
        Lib("ssd1306-u8g2", "olikraus/U8g2@2.36.18", "ssd1306", 0x3C, "", {}, {}, lambda: " drawn",
            ["{display: {device: ssd1306_u8g2, powered: true, lit: {min: 128, max: 128}, region: [0, 0, 128, 1]}, within: 3s}",
             "{display: {device: ssd1306_u8g2, lit: {min: 240, max: 240}, region: [10, 20, 30, 8]}}"], "a frame and a box",
            other_steps=["{display: {device: ssd1306_u8g2, lit: {min: 241, max: 241}, region: [10, 20, 30, 8]}, within: 1s}"])],
    "more": [
        Lib("mpu6050-i2cdevlib", "electroniccats/MPU6050@1.4.5", "mpu6050", 0x69, IMU + ", temperature_c: 31", IMU_A, IMU_B,
            lambda x, z, g: f" {near(x / 1000, 2, 0.01)} {near(z / 1000, 2, 0.01)} {near(g, 0, 0.4)} 31", what="raw acceleration, rotation, temperature; not the DMP"),
        Lib("vl53l0x-adafruit", "adafruit/Adafruit_VL53L0X@1.2.5", "vl53l0x", 0x29, "distance_mm: {d}", dict(d=412), dict(d=150), lambda d: f" {d} 0", what="ST's own API: one range")],
    "analog": [
        Lib("max31855", "adafruit/Adafruit MAX31855 library@1.4.2", "max31855", "bus: <spi>, cs: <p0>", "thermocouple_c: {t}, internal_c: {i}", dict(t=123.25, i=25.5), dict(t=-20.5, i=30),
            lambda t, i: f" {near(t, 2, 0)} {near(i, 2, 0)}", what="thermocouple and cold junction"),
        Lib("max6675", "robtillaart/MAX6675@0.3.4", "max6675", "bus: <spi>, cs: <p1>", "thermocouple_c: {t}", dict(t=300.25), dict(t=1000), lambda t: f" {near(t, 2, 0)}", what="thermocouple"),
        Lib("max31865", "adafruit/Adafruit MAX31865 library@1.6.2", "max31865", "bus: <spi>, cs: <p2>", "temperature_c: {t}", dict(t=42), dict(t=-15), lambda t: f" {near(t, 1, 0.1)}",
            what="PT100, three wires"),
        Lib("mcp3008", "adafruit/Adafruit MCP3008@1.3.3", "mcp3008", "bus: <spi>, cs: <p3>", "vref_v: 3.3, ch0_v: {a}, ch7_v: {b}", dict(a=1.65, b=3), dict(a=0.5, b=1),
            lambda a, b: f" {near(a / 3.3 * 1024, 0, 1)} {near(b / 3.3 * 1024, 0, 1)} {near((b - 0) / 3.3 * 1024, 0, 1)}", what="two channels, one differential"),
        Lib("ads1220", "wollewald/ADS1220_WE@1.0.25", "ads1220", "bus: <spi>, cs: <p4>, lines: {drdy: <p5>}", "ain0_mv: {a}, ain1_mv: {b}", dict(a=1650, b=1642.5), dict(a=800, b=805),
            lambda a, b: f" {near(a, 1, 0.1)} {near(a - b, 3, 0.002)}", what="one single-ended, one differential with gain 128"),
        Lib("lis3dh-spi", "adafruit/Adafruit LIS3DH@1.3.0", "lis3dh", "bus: <spi>, cs: <p6>", "x_mg: {x}, y_mg: 0, z_mg: {z}", dict(x=250, z=900), dict(x=-500, z=-250),
            lambda x, z: f" {near(x * 9.80665 / 1000, 1, 0.1)} {near(z * 9.80665 / 1000, 1, 0.1)}", what="acceleration, over SPI"),
        Lib("mcp23s17", "adafruit/Adafruit MCP23017 Arduino Library@2.3.2", "mcp23s17", "bus: <spi>, cs: <p7>", "gpa: 0, gpb: 0x{p:02X}", dict(p=0xFE), dict(p=0xFD),
            lambda p: pins(p & 1, p >> 1 & 1), ["{spi: {device: mcp23s17, write: [0x40, 0x12, 0x01]}, within: 3s}"], "a pin set, two read")],
    "cards": [
        Lib("sdcard", "greiman/SdFat@2.3.1", "sdcard", "bus: <spi>, cs: <p0>", "", {}, {}, lambda: " 24 line 2", ["{file: {device: sdcard, path: /LOG.TXT, contains: 'line 1\\s+line 2\\s+line 3'}, within: 3s}"],
            "a file written, closed, read back"),
        Lib("mfrc522", "miguelbalboa/MFRC522@1.4.12", "mfrc522", "bus: <spi>, cs: <p1>", 'card: "{c}"', dict(c="04A1B2C3"), dict(c="04112233445566"), lambda c: f" {c}", what="the number of a card"),
        Lib("xpt2046", "paulstoffregen/XPT2046_Touchscreen@0.0.0-alpha+sha.26b691b2c8", "xpt2046", "bus: <spi>, cs: <p3>, lines: {penirq: <p4>}", 'pen: "{x},{y}"', dict(x=10, y=60), dict(x=90, y=50),
            pen, what="where the pen is, its interrupt")],
    "screens": [
        Lib("ili9341", "adafruit/Adafruit ILI9341@1.7.1", "ili9341", "bus: <spi>, cs: <p0>, dc: <p1>", "", {}, {}, lambda: " drawn", [lit("ili9341", 1600), lit("ili9341", 1600, "[0, 0, 240, 320]")],
            "a box on black", other_steps=[lit("ili9341", 1601)]),
        Lib("st7789", "adafruit/Adafruit ST7735 and ST7789 Library@1.12.0", "st7789", "bus: <spi>, cs: <p3>, dc: <p4>", "", {}, {}, lambda: " drawn",
            [lit("st7789", 1600, "[180, 180, 40, 40]"), lit("st7789", 1600, "[0, 0, 240, 240]")],
            "a box on black; its rotation 0 is upside down to the picture that the part takes without MADCTL", other_steps=[lit("st7789", 1601, "[180, 180, 40, 40]")]),
        Lib("w25q32", "adafruit/Adafruit SPIFlash@5.1.4", "w25q32", "bus: <spi>, cs: <p6>", "", {}, {}, lambda: " EF4016 300 0", what="its identity, a sector erased, 300 bytes over two page ends, read back")],
    "radio": [
        Lib("sx1262", "jgromes/RadioLib@8.0.0", "sx1262", "bus: <spi>, cs: <p0>, lines: {busy: <p1>, dio1: <p2>}", "", {}, {}, lambda: r" 0 LED on -97 -5\.25",
            ["{lora: {data: '^hello$'}, within: 9s}", "{uart: 'listening', within: 3s, new: false}", "send: {lora: {data: LED on, rssi_dbm: -97, snr_db: -5.25}}"], "LoRa: one packet sent, one received",
            other_steps=["{lora: {data: '^goodbye$'}, within: 3s}"])],
    "pins": [
        Lib("dht22", "adafruit/DHT sensor library@1.4.7", "dht22", "bus: pin, pin: <p0>", AIR, AIR_A, AIR_B, air, what="temperature and humidity"),
        Lib("dht11", "adafruit/DHT sensor library@1.4.7", "dht11", "bus: pin, pin: <p6>", AIR, dict(t=19, h=61), dict(t=30, h=35), air, what="temperature and humidity"),
        Lib("ds18b20", "milesburton/DallasTemperature@4.1.0", "ds18b20", "bus: pin, pin: <p2>", "temperature_c: {t}", dict(t=23.5), dict(t=-10.0625), lambda t: f" 1 {near(t, 2, 0.005)}",
            what="found on the wire, temperature (with OneWire 2.3.8)"),
        Lib("hx711", "bogde/HX711@0.7.5", "hx711", "bus: pin, pins: {sck: <p3>, dout: <p4>}", "load_kg: {kg}", dict(kg=2.5), dict(kg=-0.4), lambda kg: f" {near(kg / 5 * 1e-3 * 256 * 2**23, 0, 1)}", what="the code of a 5 kg cell"),
        Lib("hcsr04", "martinsos/HCSR04@2.0.0", "hcsr04", "bus: pin, pins: {trig: <p5>, echo: <p1>}", "distance_cm: {d}", dict(d=155), dict(d=20),
            lambda d: f" {near(d * 343 / 340, 1, 0.5)}", what="distance; it reckons with sound at 343 m/s, the part's data sheet with 340"),
        Lib("max6675-pins", "adafruit/MAX6675 library@1.1.2", "max6675", "bus: spi, cs: <p10>, pins: {sck: <p8>, miso: <p9>}", "thermocouple_c: {t}", dict(t=300.25), dict(t=1000), lambda t: f" {near(t, 2, 0)}",
            what="thermocouple, its own clock on pins")],
    "tft": [
        Lib("tft-espi", "bodmer/TFT_eSPI@2.5.43", "st7789", "bus: <spi>, cs: <p0>, dc: <p1>", "", {}, {}, lambda: " drawn", [lit("tft_espi", 1600), lit("tft_espi", 1600, "[0, 0, 240, 320]")],
            "a box on black", other_steps=[lit("tft_espi", 1601)])],
    "leds": [
        Lib("fastled", "fastled/FastLED@3.10.10", "", "", "", {}, {}, lambda: " shown", ['{ws2812: {pin: <p3>, leds: ["#ff0000", "#00ff00", "#0000ff"]}, within: 2s, new: false}'], "three LEDs of a WS2812 strip",
            other_steps=['{ws2812: {pin: <p3>, leds: ["#ff0000", "#00ff00", "#0000fe"]}, within: 1s, new: false}'])],
    "gps": [
        Lib("gps", "adafruit/Adafruit GPS Library@1.9.0", "service", "gps: {uart: <uart>, baud: 9600, fix: {lat: {a}, lon: {o}, alt: 40.0, sats: {n}}}", "", dict(a=41.0082, o=28.9784, n=8), dict(a=39.93, o=32.86, n=5),
            lambda a, o, n: f" 1 {near(a, 4, 0.0001)} {near(o, 4, 0.0001)} 40 {n}", ["{gps: {received: '^.PMTK220,1000'}, within: 3s, new: false}"], "its settings heard, position, height, satellites")],
    "modbus": [
        Lib("modbusmaster", "4-20ma/ModbusMaster@2.0.1", "service",
            "modbus: {uart: <uart>, baud: 9600, devices: {meter: {unit: 1, input: {start: 0, values: [{v}, 77]}, holding: {start: 16, values: [5, 6]}}}}", "", dict(v=2301), dict(v=2284),
            lambda v: f" 0 {v} 77 0 1000 2", ["{modbus: {device: meter, write: holding, addr: 16, value: 1000}, within: 2s, new: false}"],
            "two registers read, one written and read back, an address that is not there")],
    "hands": [
        Lib("bounce2", "thomasfredericks/Bounce2@2.72", "", "", "", {}, {}, lambda: " 1 1",
            ["{uart: 'ready', within: 9s}", "drive: {<p0>: 0}", "{uart: 'down', within: 2s}", "drive: {<p0>: 1}"], "a button pressed and released", other_steps=["{uart: 'down', within: 1s}"]),
        Lib("encoder", "paulstoffregen/Encoder@1.4.4", "", "", "", {}, {}, lambda: " 4",
            ["{uart: 'turn', within: 9s, new: false}", "drive: {<p1>: 0}", "{uart: 'at 1$', within: 2s}", "drive: {<p2>: 0}", "{uart: 'at 2$', within: 2s}", "drive: {<p1>: 1}", "{uart: 'at 3$', within: 2s}",
             "drive: {<p2>: 1}"], "one notch: four edges", other_steps=["{uart: 'at 5$', within: 1s}"])],
    "net": [
        Lib("pubsubclient", "knolleary/PubSubClient@2.8", "w5500", "bus: <spi>, cs: <p0>", "", {}, {}, lambda: " 1 on", ["{mqtt: {topic: tele/one, payload: '^hello$'}, within: 12s}",
            "{uart: 'one listens', within: 3s, new: false}", "send: {mqtt: {topic: cmd/one, payload: 'on'}}"], "MQTT over a W5500: one message each way", other_steps=["{mqtt: {topic: tele/one, payload: '^goodbye$'}, within: 1s}"]),
        Lib("mqtt-256dpi", "256dpi/MQTT@2.6.0", "", "", "", {}, {}, lambda: " 1 off", ["{mqtt: {topic: tele/two, payload: '^hello$'}, within: 12s, new: false}",
            "{uart: 'two listens', within: 3s, new: false}", "send: {mqtt: {topic: cmd/two, payload: 'off'}}"], "MQTT: one message each way", other_steps=["{mqtt: {topic: tele/two, payload: '^goodbye$'}, within: 1s}"]),
        Lib("arduinohttpclient", "arduino-libraries/ArduinoHttpClient@0.6.2", "", "", "", {}, {}, lambda: " 200 application/json", ["{http: {method: GET, path: '^/room$'}, within: 5s, new: false}"], "a GET",
            other_steps=["{http: {method: POST, path: '^/room$'}, within: 1s, new: false}"]),
        Lib("arduinojson", "bblanchon/ArduinoJson@7.4.3", "service", "http: {routes: [{method: GET, path: /room, type: application/json, body: '{\"t\": {t}, \"on\": [1, {n}]}'}]}", "", dict(t=21.5, n=4), dict(t=-3.25, n=9),
            lambda t, n: f" {near(t, 2, 0)} {n}", what="the answer's numbers")],
    }


def known(board, sketch):
    return [lib for lib in SKETCHES[sketch] if (board, lib.name) not in GAPS]


def scenario(board, sketch, steps, wrong=(), where="../.pio/build"):
    return written(board, f"libraries-{board}-{sketch}", known(board, sketch), f"{where}/{board}_{sketch}/firmware.elf", steps, wrong, SERVICES.get(sketch))


def written(board, name, libs, firmware, steps, wrong=(), service=None):
    """The text of a scenario for these libraries; those named in `wrong` get other inputs (or no part), which the firmware then reports."""
    _, _, lines, engine, bus, _ = BOARDS[board]
    parts = []
    services = [service] if service else []
    for lib in libs:
        if lib.model == "service":
            services.append("  " + re.sub(r"\{(\w)\}", lambda m: str((lib.other if lib.name in wrong else lib.good)[m[1]]), lib.address))
        if lib.model in ("", "service"):
            continue   # looked at on the pin itself, or played by the scenario
        if lib.name in wrong and not lib.sets and not lib.other_steps:
            continue   # nothing to set: the part is not there
        text = lib.part(bus, lib.other if lib.name in wrong else lib.good)
        if lib.name == "tca9548a":
            parts.append("    - {name: behind, model: bh1750, bus: %s, address: 0x23, mux: {part: tca9548a, channel: 3}}" % bus)
            parts.insert(len(parts) - 1, f"    - {text}")
        else:
            parts.append(f"    - {text}")
    spi, pins_of = PINS[board]
    text = "\n".join(["board:", f"  name: {name}", f"  engine: {engine}", f"  {lines}", *(["  parts:", *parts] if parts else []),
                      f"firmware: {firmware}", "timeout: 30s", *(["services:", *services] if services else []), "steps:"] + [f"  - {e}" if e.startswith(("send:", "drive:", "{after:")) else f"  - expect: {e}" for e in steps]) + "\n"
    return re.sub(r"<p(\d+)>", lambda m: pins_of[int(m[1])], text.replace("<spi>", spi).replace("<uart>", UART[board]))


def main():
    ini = ["; Simora phase 46/03, written by gen.py: libraries of PlatformIO's registry as they are, without Verino.", "[env]", "framework = arduino", ""]
    for board, (platform, name, *_) in BOARDS.items():
        for sketch in SKETCHES:
            libs = known(board, sketch)
            if not libs:
                continue
            ini += [f"[env:{board}_{sketch}]", f"platform = {platform}", f"board = {name}", f"build_src_filter = +<{sketch}.cpp>"]
            if platform.startswith("ststm32"):
                ini += ["platform_packages = platformio/toolchain-gccarmnoneeabi@~1.120301.0"]
            if (board, sketch) in FLAGS:
                ini += ["build_flags = " + FLAGS[board, sketch]]
            ini += ["lib_deps =", *dict.fromkeys(f"  {lib.package}" for lib in libs), ""]
            (HERE / "sim").mkdir(exist_ok=True)
            head = f"Build first: pio run -e {board}_{sketch}"
            other = next(lib for lib in libs if lib.name in WRONG[sketch])
            wrong = other.name
            steps = [e for lib in libs for e in lib.expects()]
            (HERE / "sim" / f"scenario-{board}-{sketch}.yaml").write_text(f"# Phase 46/03, written by gen.py: libraries as they are. {head}\n" + scenario(board, sketch, steps))
            (HERE / "sim" / f"scenario-{board}-{sketch}-fail.yaml").write_text(
                f"# MUST FAIL: {wrong} {'does not do what the last step expects' if other.other_steps else 'reads other values than the scenario expects'}. {head}\n" + scenario(board, sketch, [*steps, *other.other_steps], [wrong]))
    (HERE / "platformio.ini").write_text("\n".join(ini))


if __name__ == "__main__":
    main()
