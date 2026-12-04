"""I/O expanders: interrupt outputs of the chip models and the pin helpers in simora/expanders.py."""
import pytest

from simora import expanders, model


def test_pcf8574_int_follows_the_last_read():       # NXP rev. 5, 8.3: open drain, active low
    p = model.load("pcf8574")
    assert p.lines["int"] == 1
    p.set_input("pins", 0xFE)                         # P0 pulled low: differs from the last read
    assert p.lines["int"] == 0
    p.set_input("pins", 0xFF)                         # back to what the port showed: released
    assert p.lines["int"] == 1
    p.set_input("pins", 0xFE)
    assert p.i2c_read(1) == b"\xfe" and p.lines["int"] == 1    # a read resets it
    p.set_input("pins", 0xFF)
    assert p.lines["int"] == 0                        # a change from the read value asserts it again
    p.i2c_write(bytes([0xFF]))
    assert p.lines["int"] == 1                        # so does a write


def test_pcf8574_int_twin_pin_written_low_never_interrupts():
    p = model.load("pcf8574")
    p.i2c_write(bytes([0xFE]))                        # P0 sinks: the outside cannot change what it reads
    p.set_input("pins", 0xFE)
    assert p.lines["int"] == 1


def _mcp(*writes):
    m = model.load("mcp23017")
    for w in writes:
        m.i2c_write(bytes(w))
    return m


def test_mcp23017_change_interrupt_and_capture():   # DS20001952C 3.6
    m = _mcp([0x04, 0x01, 0x00])                      # GPINTENA bit 0, compare with the previous value
    assert m.lines == {"inta": 1, "intb": 1}          # IOCON 0: push-pull, active low
    m.set_input("gpa", 0xFE)
    assert m.lines["inta"] == 0 and m.lines["intb"] == 1
    m.set_input("gpa", 0xFF)                          # a second change: INTF and INTCAP keep the first
    m.i2c_write(bytes([0x0E]))
    assert m.i2c_read(1) == b"\x01"
    m.i2c_write(bytes([0x10]))
    assert m.i2c_read(1) == b"\xfe" and m.lines["inta"] == 1   # reading INTCAPA clears it
    m.i2c_write(bytes([0x0E]))
    assert m.i2c_read(1) == b"\x00"


def test_mcp23017_defval_interrupt_reasserts_while_unlike():
    m = _mcp([0x06, 0x00, 0x01], [0x08, 0x00, 0x01], [0x04, 0x00, 0x01])   # GPB0 while low (DEFVAL 1)
    m.set_input("gpb", 0xFE)
    assert m.lines["intb"] == 0
    m.i2c_write(bytes([0x13]))
    m.i2c_read(1)                                     # GPIOB read: cleared, but GPB0 is still low
    assert m.lines["intb"] == 0
    m.set_input("gpb", 0xFF)
    m.i2c_write(bytes([0x13]))
    m.i2c_read(1)
    assert m.lines["intb"] == 1


def test_mcp23017_mirror_polarity_and_open_drain():
    m = _mcp([0x04, 0x01, 0x00], [0x0A, 0x42])        # MIRROR + INTPOL: both lines, active high
    assert m.lines == {"inta": 0, "intb": 0}
    m.set_input("gpa", 0xFE)
    assert m.lines == {"inta": 1, "intb": 1}
    m.i2c_write(bytes([0x0B, 0x46]))                  # IOCON at 0x0B is the same register; ODR wins
    assert m.regs[0x0A] == 0x46 and m.lines == {"inta": 0, "intb": 0}


def test_mcp23017_twin_output_pins_do_not_interrupt():
    m = _mcp([0x00, 0xFE, 0xFF], [0x04, 0x01, 0x00])  # GPA0 an output with GPINTEN set
    m.set_input("gpa", 0xFE)
    m.i2c_write(bytes([0x14, 0x01, 0x00]))            # and its latch changes
    assert m.lines["inta"] == 1


def test_mcp23017_read_ahead_from_intf_does_not_clear():   # Renode's bridge reads 32 bytes ahead
    m = _mcp([0x04, 0x01, 0x00])
    m.set_input("gpa", 0xFE)
    m.i2c_write(bytes([0x0E]))
    m.i2c_read(32)
    assert m.lines["inta"] == 0


def test_pin_helpers():
    assert expanders.parse("io.GPA0") == ("io", "GPA0")
    assert expanders.index("mcp23017", "GPB7") == 15
    assert expanders.check("pcf8574", "P9", "led")
    assert expanders.check("pca9685", "LED0", "button")
    assert not expanders.check("pca9685", "LED15", "servo")
    with pytest.raises(ValueError):
        expanders.parse("GPA0")
