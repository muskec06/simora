# Phase 45 / 06 — A second USB driver

**Why:** the models of 45/04 and 05 were written beside ST's driver, so they answer what that driver asks. TinyUSB (MIT) has drivers of its own for both units.

**To do** (simora)
- spikes/usb-tinyusb: a CDC port with TinyUSB on the HAL, for the Black Pill and the Blue Pill.
- What it finds: the interrupt of the packet-memory unit after a cleared CTR; GSNPSID, GHWCFG2 to 4 and the number of endpoints of the OTG unit by chip.

**Done when:** both print, take a typed line of 191 bytes and survive a pulled cable; the twins (no terminal) fail; the pairs of 45/04 and 05 are still right.
