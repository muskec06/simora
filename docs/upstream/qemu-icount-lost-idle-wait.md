# QEMU: with -icount sleep=on and two vCPUs the machine can stand still until an unrelated event

To file at https://gitlab.com/qemu-project/qemu/-/issues/new (the maintainer files it; status: drafted 2026-12-26; seen on 9.2.2, Espressif's tree).

**Title:** icount: idle machine misses its warp timer when the round-robin kick timer is deleted (accel/tcg/icount-common.c)

**Body:**

`icount_start_warp_timer()` arms `icount_warp_timer` for the earliest QEMU_CLOCK_VIRTUAL deadline. With two vCPUs that is often the round-robin kick timer. When both vCPUs
halt, `rr_wait_io_event()` deletes the kick timer, but the warp timer stays armed for it. It fires, `icount_warp_rt()` moves the clock, no virtual timer has expired, so nothing
is notified and `vm_clock_warp_start` is -1. The main loop goes to sleep with no warp timer. The guest's next timer waits until something else wakes the main loop:
with `-nic user` that is slirp's 500 ms timeout.

Seen as: an idle dual-core guest whose 10 ms tick stands still for half a second, several times a minute (46 % of real time in total on an ESP32 guest with a network).
More likely with a short kick period (ours is 100 us of virtual time).

Fix used in Simora: `icount_timer_cb()` calls `icount_start_warp_timer()` after `icount_warp_rt()`; it does nothing unless all vCPUs are idle.
