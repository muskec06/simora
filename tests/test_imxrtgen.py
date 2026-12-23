# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""The needs of the i.MX RT1064 buses (simora/imxrtgen.py)."""
import json

from simora.imxrtgen import DATA, bus_needs, import_pads


def test_lpi2c1():
    scl, sda, clock = bus_needs("lpi2c1").split(";")
    # NXP's pin data: GPIO_AD_B1_00 carries LPI2C1_SCL in mode 3, input select 0x401F84CC = 1; GPIO_SD_B1_04 in mode 2, select 0
    assert scl == "SCL:401f80fc,f,3&401f84cc,7,1|401f81e4,f,2&401f84cc,7,0"
    assert sda.count("|") == 1 and clock == "clock:400fc070,c0,c0"   # CCM_CCGR2 CG3


def test_lpspi():
    sck, mosi, miso, clock = bus_needs("lpspi4").split(";")
    assert sck.startswith("SCK:") and "&" not in sck + mosi and miso.count("&") == 2   # only MISO comes in through a select
    assert clock == f"clock:400fc06c,{3 << 6:x},{3 << 6:x}"   # CCM_CCGR1 CG3


def test_clock_of_lpi2c4_sits_apart():
    assert bus_needs("lpi2c4").endswith("clock:400fc080,3000000,3000000")   # CCM_CCGR6 CG12


def test_other_buses_need_nothing():
    assert [bus_needs(b) for b in ("lpuart1", "lpi2c5", "lpspi", "i2c1", "")] == [""] * 5


def test_import(tmp_path):
    src = tmp_path / "x.dtsi"
    src.write_text("/omit-if-no-ref/ iomuxc_gpio_ad_b1_00_lpi2c1_scl: IOMUXC_GPIO_AD_B1_00_LPI2C1_SCL {\n"
                   "\t\tpinmux = <0x401f80fc 3 0x401f84cc 1 0x401f82ec>;\n\t};\n"
                   "/omit-if-no-ref/ iomuxc_gpio_ad_b0_00_lpi2c1_scls: X {\n\t\tpinmux = <0x401f80bc 4 0x0 0 0x401f82ac>;\n\t};\n")
    got = import_pads(src)
    assert got == {"lpi2c1_scl": [["GPIO_AD_B1_00", 0x401F80FC, 3, 0x401F84CC, 1]]}
    assert got["lpi2c1_scl"][0] in json.loads(DATA.read_text())["lpi2c1_scl"]
