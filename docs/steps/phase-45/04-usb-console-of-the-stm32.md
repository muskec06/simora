# Phase 45 / 04 — The USB console of the STM32

**Why:** a Black Pill has no USB-to-serial chip, so most Arduino sketches for it print over the chip's own USB (`-DPIO_FRAMEWORK_ARDUINO_ENABLE_CDC -DUSBCON`). Renode has no OTG unit: nothing was heard.

**To do** (simora)
- simora/engines/Stm32Otg.cs, written from the reference manuals: the device side of the OTG full-speed unit and a computer that finds a CDC port and opens it. `uart: usb`, the step `usb`, the
  cable on the page and `simora init` as on the ESP32-C3.
- The unit's clock (PLL Q, PLLSAI, MSI) and pins are asked for; the failure says which is wrong.
- `model_file`: a model that names another model's class is compiled again when that one changes.

**Out of scope:** the USB units without OTG (F1, G4, L432, G0B1, C0), TinyUSB, host mode, other classes.

**Done when:** spikes/usb-console-stm32: unchanged sketches on the F411, F446 and L476 print and hear, `while (!Serial)` waits for the terminal, a power cut, a pulled cable and a snapshot are
survived; the twins fail; checks/own_page.py usb_blackpill.
