# Phase 45 / 05 — The USB unit of the Blue Pill and the smaller STM32

**Why:** the F1, L432, G4, G0B1 and C071 have another USB unit than the F4: endpoint registers whose bits toggle and a packet memory. A Blue Pill over USB is as common as a Black Pill.

**To do** (simora)
- The computer of 45/04 goes into a file of its own (simora/engines/UsbComputer.cs), which both units use: `model_file` joins its text, as Renode's compiler cache wants it.
- simora/engines/Stm32UsbFs.cs: the unit, its two buffers for a bulk OUT endpoint, its interrupt beside CAN's on the F1, and SYSCFG_ITLINE8 on the G0B1, which ST's handler asks first.
- `SimoraClockTree.Usb`: USBPRE, CLK48SEL, USBSEL.

**Out of scope:** the F7 and H7, TinyUSB, CubeMX, the L452 (its chip data are in, no run).

**Done when:** spikes/usb-console-stm32 runs on eight chips with twins, a typed line of 191 bytes comes back whole, and a power cut, a pulled cable and a snapshot are survived on the Blue Pill too.
