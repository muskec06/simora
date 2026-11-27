"""Pin names in scenarios: STM32 boards on Renode use PA0..PH15, ESP32 on QEMU uses GPIO0..GPIO39."""
import re

STM32 = re.compile(r"^P([A-H])([0-9]|1[0-5])$")
ESP32 = re.compile(r"^GPIO([0-9]|[1-3][0-9])$")


def parse(name: str, engine: str):
    """('C', 13) for PC13 on renode, 13 for GPIO13 on qemu; None when the name does not fit the engine."""
    if engine == "renode":
        m = STM32.match(name)
        return (m.group(1), int(m.group(2))) if m else None
    if engine == "qemu":
        m = ESP32.match(name)
        return int(m.group(1)) if m else None
    return None


def example(engine: str) -> str:
    return {"renode": "PA0..PH15", "qemu": "GPIO0..GPIO39"}.get(engine, "?")
