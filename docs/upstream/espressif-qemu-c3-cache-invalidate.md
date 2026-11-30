# espressif/qemu: ESP32-C3 cache keeps a stale copy of a flash page across an invalidation (OTA boots fail)

To file at https://github.com/espressif/qemu/issues/new (the maintainer files it; status: drafted 2026-11-30).

**Title:** esp32c3_cache: cache invalidation does not refill mapped pages, so an app written by OTA crashes at boot

**Body:**

`esp32c3_write_mmu_value()` (hw/misc/esp32c3_cache.c, esp-develop) copies a 64 KB flash page into the cache
memory when an MMU entry is written, and only when the entry's value changes. A write to
`EXTMEM_ICACHE_SYNC_CTRL` with `INVALIDATE_ENA` only reports `SYNC_DONE`; the copied pages are kept.

ESP-IDF's OTA maps the new partition while it writes it (image checks during the download). The page copies are
taken from a half-written partition. After `esp_restart()` the second-stage bootloader writes the same MMU
values for the new app, so nothing is reloaded and the app runs from the stale copies: "Panic handler entered
multiple times", then the bootloader rolls back to the factory app. On the chip, the invalidation that ESP-IDF
requests after flash writes and at boot makes the cache refill from flash.

Reproduce: ESP-IDF's `esp_https_ota` from a factory app into ota_0 on `-machine esp32c3`, two-OTA partition table,
rollback enabled. The same image boots when it is flashed as the factory app; the same flow works on
`-machine esp32s3`.

Fix used in Simora (hw/misc/esp32c3_cache.c): on a write of `ICACHE_SYNC_CTRL` with `INVALIDATE_ENA`, re-read every
valid mapped page from the flash (decrypting when flash encryption is on) and `tb_flush()` the translated code.
With it the OTA scenario passes (factory -> ota_0 -> marked valid) and the other ESP32-C3 scenarios are unchanged.
