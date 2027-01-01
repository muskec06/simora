# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes platformio.ini and the scenarios of this spike: python3 spikes/libraries/gen.py. LIBS is also what checks/libraries.py judges one by one."""
import re
from pathlib import Path

HERE = Path(__file__).parent
BOARDS = {"blackpill": ("ststm32@20.1.0", "blackpill_f411ce", "platform: stm32:STM32F411CE\n  uart: usart1\n  hse_hz: 25000000", "renode", "i2c1", "STM32F411"),
          "esp32c3": ("espressif32@9.0.0", "esp32-c3-devkitm-1", "machine: esp32c3", "qemu", "i2c0", "ESP32-C3")}
# What does not run yet, and why: not expected by the scenarios, told in docs/libraries.md
NO_NACK = "its `begin()` resets the part and wants the last byte of that command refused; Simora refuses an address, not a byte"
GAPS = {("blackpill", "max17048"): NO_NACK, ("esp32c3", "max17048"): NO_NACK,
        ("esp32c3", "mb85rc256v"): "its `begin()` asks the reserved address 7Ch for the identity, which QEMU's I2C unit does not offer to a part",
        ("blackpill", "vl53l0x-adafruit"): "it asks 200 times whether a measurement is there, without a pause; on the chip that is more than 30 ms of I2C, in Simora's STM32 none"}
WRONG = {"sensors": "bmp280", "motion": "lis3dh", "chips": "pcf8574", "more": "mpu6050-i2cdevlib"}   # whose inputs the committed twin changes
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
    """One library: its line, its package in the registry, the part (model, address, inputs, other inputs), what it prints for given inputs, further steps."""

    def __init__(self, name, package, model, address, sets, good, other, says, steps=(), what="", other_steps=()):
        self.name, self.package, self.model, self.address, self.sets, self.good, self.other, self.says, self.steps, self.what, self.other_steps = (
            name, package, model, address, sets, good, other, says, steps, what, other_steps)

        self.part_name = re.sub(r"^(?=\d)", "ic", name.replace("-", "_"))

    def part(self, bus, values):
        given = f", set: {{{self.sets.format(**values)}}}" if self.sets else ""
        return f"{{name: {self.part_name}, model: {self.model}, bus: {bus}, address: 0x{self.address:02X}{given}}}"

    def expects(self):
        line = f"{{uart: '^LIB {self.name}{self.says(**self.good)}$', within: 12s, new: false}}"
        return [*self.steps, line] if "i2c:" in "".join(self.steps) else [line, *self.steps]   # a write comes before the line that reports it


def pins(a, b):
    return f" {a:d} {b:d}"


AIR_A, AIR_B = dict(t=23.5, h=40), dict(t=-7.5, h=71)
IMU_A, IMU_B = dict(x=250, z=900, g=100), dict(x=-500, z=-250, g=-45)


def air(t, h):
    return f" {near(t, 1, 0.1)} {near(h, 1, 0.1)}"


def motion(x, z, g):
    return f" {ms2(x)} {ms2(z)} {near(g, 0, 0.4)}"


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
        Lib("vl53l0x-adafruit", "adafruit/Adafruit_VL53L0X@1.2.5", "vl53l0x", 0x29, "distance_mm: {d}", dict(d=412), dict(d=150), lambda d: f" {d} 0", what="ST's own API: one range"),
    ]}


def scenario(board, sketch, steps, wrong=(), where="../.pio/build"):
    """The text of a scenario for these libraries; those named in `wrong` get other inputs (or no part), which the firmware then reports."""
    _, _, lines, engine, bus, _ = BOARDS[board]
    parts = []
    for lib in SKETCHES[sketch]:
        if lib.name in wrong and not lib.sets and not lib.other_steps:
            continue   # nothing to set: the part is not there
        text = lib.part(bus, lib.other if lib.name in wrong else lib.good)
        if lib.name == "tca9548a":
            parts.append("    - {name: behind, model: bh1750, bus: %s, address: 0x23, mux: {part: tca9548a, channel: 3}}" % bus)
            parts.insert(len(parts) - 1, f"    - {text}")
        else:
            parts.append(f"    - {text}")
    return "\n".join(["board:", f"  name: libraries-{board}-{sketch}", f"  engine: {engine}", f"  {lines}", "  parts:", *parts,
                      f"firmware: {where}/{board}_{sketch}/firmware.elf", "timeout: 30s", "steps:"] + [f"  - expect: {e}" for e in steps]) + "\n"


def main():
    ini = ["; Simora phase 46/03, written by gen.py: libraries of PlatformIO's registry as they are, without Verino.", "[env]", "framework = arduino", ""]
    for board, (platform, name, *_) in BOARDS.items():
        for sketch, libs in SKETCHES.items():
            ini += [f"[env:{board}_{sketch}]", f"platform = {platform}", f"board = {name}", f"build_src_filter = +<{sketch}.cpp>"]
            if platform.startswith("ststm32"):
                ini += ["platform_packages = platformio/toolchain-gccarmnoneeabi@~1.120301.0"]
            ini += ["lib_deps =", *dict.fromkeys(f"  {lib.package}" for lib in libs), ""]
            (HERE / "sim").mkdir(exist_ok=True)
            head = f"Build first: pio run -e {board}_{sketch}"
            wrong = WRONG[sketch]
            steps = [e for lib in libs if (board, lib.name) not in GAPS for e in lib.expects()]
            (HERE / "sim" / f"scenario-{board}-{sketch}.yaml").write_text(f"# Phase 46/03, written by gen.py: libraries as they are. {head}\n" + scenario(board, sketch, steps))
            (HERE / "sim" / f"scenario-{board}-{sketch}-fail.yaml").write_text(
                f"# MUST FAIL: {wrong} reads other values than the scenario expects. {head}\n" + scenario(board, sketch, steps, [wrong]))
    (HERE / "platformio.ini").write_text("\n".join(ini))


if __name__ == "__main__":
    main()
