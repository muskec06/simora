# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
# PlatformIO: builds the stack of the Adafruit TinyUSB Library without its Arduino part.
from pathlib import Path

Import("env")   # noqa: F821
src = Path(env.subst("$PROJECT_LIBDEPS_DIR"), env.subst("$PIOENV"), "Adafruit TinyUSB Library", "src")   # noqa: F821
env.Append(CPPPATH=[str(src)])   # noqa: F821
env.BuildSources("$BUILD_DIR/tinyusb", str(src), "+<tusb.c> +<common/*.c> +<device/*.c> +<class/cdc/cdc_device.c> +<portable/st/stm32_fsdev/*.c> +<portable/synopsys/dwc2/*.c>")   # noqa: F821
