# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Writes the projects spikes/idf-* but their main.c: python3 spikes/libraries/components.py. Components of Espressif's registry as they are, on ESP-IDF, without Verino.
A project for each, not an env: a project has one list of components, and two of them may hold the same function."""
from copy import copy
from pathlib import Path

from gen import BOARDS, PANEL, SKETCHES, lit, near, written

SPIKES = Path(__file__).resolve().parents[1]
BOARD, ENV = "esp32c3", "esp32c3"
PLATFORM, NAME = BOARDS[BOARD][:2]
ARDUINO = {lib.name: lib for libs in SKETCHES.values() for lib in libs}


def like(other, name, package, **changes):
    """The row of an Arduino library for a component that does the same with the same part."""
    lib = copy(ARDUINO[other])
    lib.name, lib.package = name, package
    for key, value in changes.items():
        setattr(lib, key, value)
    lib.part_name = name.replace("-", "_")
    return lib


def touch(x, y):
    """The component's pixels: the plate's voltage in 12 bits, over 4096, times the width or the height it is told."""
    return "".join(f" {near((lo + (hi - lo) * p / 100) * size, 0, 2)}" for (lo, hi), p, size in ((PANEL["x"], x, 240), (PANEL["y"], y, 320)))


LIB, ESP = "esp-idf-lib/", "espressif/"
PROJECTS = {
    "idf-lib": [
        like("bmp280", "bmp280", LIB + "bmp280@1.0.9"),
        like("sht31", "sht3x", LIB + "sht3x@1.0.9", address=0x45),
        like("sht4x", "sht4x", LIB + "sht4x@1.0.8"),
        like("aht20", "aht20", LIB + "aht@1.1.1"),
        like("bh1750", "bh1750", LIB + "bh1750@1.1.9", address=0x5C),
        like("ina219", "ina219", LIB + "ina219@1.0.8"),
        like("ads1115", "ads1115", LIB + "ads111x@1.2.2"),
        like("scd4x-sensirion", "scd4x", LIB + "scd4x@1.0.9"),
        like("ds3231", "ds3231", LIB + "ds3231@1.1.9"),
        like("mcp23017", "mcp23017", LIB + "mcp23x17@1.2.1"),
        like("pcf8574", "pcf8574", LIB + "pcf8574@1.0.11"),
        like("tca9548a", "tca9548a", LIB + "tca9548@1.0.8"),
        like("mcp4725", "mcp4725", LIB + "mcp4725@1.0.9"),
        like("pca9685", "pca9685", LIB + "pca9685@1.0.9", says=lambda: " 50"),
        like("lcd1602", "lcd1602", LIB + "hd44780@1.3.4")],
    "idf-sensors": [
        like("mpu6050-i2cdevlib", "mpu6050", ESP + "mpu6050@1.2.1", what="acceleration, rotation, temperature"),
        like("bh1750", "bh1750", ESP + "bh1750@2.0.0"),
        like("sht31", "sht3x", ESP + "sht3x@0.3.0"),
        like("max17048", "max17048", ESP + "max17048@0.2.0"),
        like("mcp23017", "mcp23017", ESP + "mcp23017@0.2.0"),
        like("tca9555", "tca9555", ESP + "esp_io_expander_tca95xx_16bit@2.0.2"),
        like("lis3dh", "lis2dh12", ESP + "lis2dh12@0.3.0", address=0x19, says=lambda x, z: f" {near(x / 1000, 2, 0.02)} {near(z / 1000, 2, 0.02)}",
             what="acceleration; a LIS3DH answers, whose registers are those of the LIS2DH12")],
    "idf-pins": [
        like("dht22", "dht22", LIB + "dht@1.3.0", address="bus: pin, pin: <p5>"),
        like("dht11", "dht11", LIB + "dht@1.3.0", address="bus: pin, pin: <p6>"),
        like("hx711", "hx711", LIB + "hx711@1.1.2", address="bus: pin, pins: {sck: <p8>, dout: <p9>}"),
        like("hcsr04", "hcsr04", LIB + "ultrasonic@2.0.0", address="bus: pin, pins: {trig: <p10>, echo: <p7>}", what="distance; its speed of sound is not the data sheet's 340 m/s"),
        like("ds18b20", "ds18b20", ESP + "ds18b20@0.4.0", address="bus: pin, pin: <p4>", what="found on the wire, temperature (with onewire_bus 1.1.2)"),
        like("fastled", "led_strip", ESP + "led_strip@3.1.1"),
        like("bounce2", "button", ESP + "button@4.2.3"),
        like("encoder", "knob", ESP + "knob@1.1.0", says=lambda: " 2", what="one notch of four edges: two counts",
             steps=["{uart: 'turn', within: 9s, new: false}", *("{after: 50ms, drive: {%s}}" % edge for edge in ("<p1>: 0", "<p2>: 0", "<p1>: 1", "<p2>: 1"))],
             other_steps=["{uart: 'LIB knob 3$', within: 1s, new: false}"])],
    "idf-spi": [
        like("ili9341", "ili9341", ESP + "esp_lcd_ili9341@2.1.0"),
        like("xpt2046", "xpt2046", "atanisoft/esp_lcd_touch_xpt2046@1.0.6", address="bus: <spi>, cs: <p2>", says=touch, what="where the pen is, in pixels of a 240 x 320 picture"),
        like("mfrc522", "rc522", "abobija/rc522@4.0.1", address="bus: <spi>, cs: <p5>"),
        like("max31855", "max31855", LIB + "max31855@1.1.1", address="bus: <spi>, cs: <p6>"),
        like("w25q32", "littlefs", "joltwallet/littlefs@1.23.4", model="", address="", says=lambda: " 300 0", what="a file in the chip's own flash: written, unmounted, mounted, read back",
             other_steps=["{uart: 'LIB littlefs 300 1$', within: 1s, new: false}"])],
    "idf-lvgl": [
        like("ili9341", "lvgl", "lvgl/lvgl@9.6.1", what="a box on black through esp_lvgl_port 2.9.3 and esp_lcd_ili9341",
             steps=[lit("lvgl", 1600), lit("lvgl", 1600, "[0, 0, 240, 320]")], other_steps=[lit("lvgl", 1601)])],
    "idf-net": [
        like("pubsubclient", "mqtt", ESP + "mqtt@1.2.0", address="bus: <spi>, cs: <p0>", what="MQTT over a W5500 (espressif/w5500 2.0.1): one message each way")],
}
# What a component needs and does not pin itself
NEEDS = {"idf-lib": [LIB + "i2cdev@2.3.0", LIB + "esp_idf_lib_helpers@1.4.2"], "idf-sensors": [ESP + "i2c_bus@1.5.2", ESP + "cmake_utilities@1.4.1", ESP + "sensor_hub@0.2.0", ESP + "esp_io_expander@1.2.1"],
         "idf-pins": [LIB + "esp_idf_lib_helpers@1.4.2", ESP + "onewire_bus@1.1.2"],
         "idf-spi": [ESP + "esp_lcd_touch@1.2.1"], "idf-lvgl": [ESP + "esp_lvgl_port@2.9.3", ESP + "esp_lcd_ili9341@2.1.0"], "idf-net": [ESP + "w5500@2.0.1"]}
SERVICES = {"idf-net": "  mqtt: {}"}
EXTRA = {"idf-spi": ["board_build.partitions = partitions.csv"]}   # of platformio.ini
GAPS = {("idf-sensors", "mpu6050"): "does not build with ESP-IDF 6.1: it includes driver/i2c.h without requiring the component that holds it"}
WRONG = {"idf-lib": "sht4x", "idf-sensors": "lis2dh12", "idf-pins": "ds18b20", "idf-spi": "rc522", "idf-lvgl": "lvgl", "idf-net": "mqtt"}


def libs_of(project):
    return [lib for lib in PROJECTS[project] if (project, lib.name) not in GAPS]


def scenario(project, steps, wrong=(), where="../.pio/build"):
    return written(BOARD, f"components-{project}", libs_of(project), f"{where}/{ENV}/firmware.elf", steps, wrong, SERVICES.get(project))


def main():
    for project in PROJECTS:
        at, libs = SPIKES / project, libs_of(project)
        for folder in ("sim", "src"):
            (at / folder).mkdir(parents=True, exist_ok=True)
        (at / "platformio.ini").write_text("\n".join(["; Simora phase 46/03f, written by spikes/libraries/components.py: components of Espressif's registry as they are, without Verino.",
                                                      f"[env:{ENV}]", "framework = espidf", f"platform = {PLATFORM}", f"board = {NAME}", *EXTRA.get(project, [])]) + "\n")
        packages = dict(p.rsplit("@", 1) for p in [*(lib.package for lib in libs), *NEEDS[project]])
        (at / "src" / "idf_component.yml").write_text("# Written by spikes/libraries/components.py\ndependencies:\n" + "".join(f'  {n}: "=={v}"\n' for n, v in packages.items()))
        head = "Build first: pio run -e " + ENV
        other = next(lib for lib in libs if lib.name == WRONG[project])
        steps = [e for lib in libs for e in lib.expects()]
        (at / "sim" / "scenario.yaml").write_text(f"# Phase 46/03f, written by spikes/libraries/components.py: components as they are. {head}\n" + scenario(project, steps))
        (at / "sim" / "scenario-fail.yaml").write_text(f"# MUST FAIL: {other.name} {'does not do what the last step expects' if other.other_steps else 'reads other values than the scenario expects'}. {head}\n"
                                                       + scenario(project, [*steps, *other.other_steps], [other.name]))


if __name__ == "__main__":
    main()
