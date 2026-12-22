# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""Network services a scenario runs next to the firmware (S1-09). Inside the guest they sit at fixed
addresses (GUEST_IP below), forwarded by QEMU to free ports on the host, so runs can go in parallel."""
GUEST_IP = "10.0.2.100"
GUEST_PORTS = {"http": 80, "mqtt": 1883}
