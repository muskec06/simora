# Phase 25 / 05 — A whole private firmware, end to end

**Goal:** the owner's monitoring firmware (ESP32-S3, PSRAM, two cores, IIS3DWB and an analog channel; no Verino in it) runs unchanged with a healthy and a faulty signal.

**To do**
- Its two programs with a vibration channel and with vibration plus current: learns, stays quiet on the healthy signal, reports the change on the faulty one.
- Power cuts at a flash erase, sensor unplugged and back, its watchdog, commands on the console.
- If learning takes too long in virtual time: start from a saved state, or ask the owner about a build with a short learning. Do not change its source here.
- Faults found in Simora: fixed here with a spike of our own. Faults found in the firmware: told to the owner, in chat.

**Rules (T-042):** that repository is private and under another licence. No source, build, recording or log of it in this repository or in Actions, and not its name; runs only in a session.

**Done when:** the four behaviours above were seen, or each missing one has its reason; numbers in the handoff note without details of the product.

**Out of scope:** its algorithm, changes to its repository, a library made from it.
