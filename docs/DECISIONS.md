# Lasting decisions

Every session reads this. One line: `T-NNN | date | step | decision | reason`.
A changed decision is not deleted; append "→ changed by T-MMM". `D-NNN` in the code means a Verino decision
(`../verino/docs/design/decisions.yaml`).

| No | Date | Step | Decision | Reason |
| --- | --- | --- | --- | --- |
| T-001 | 2026-11 | design | Separate repository and product; Verino uses it only through the CLI and the report format | the sim can serve every framework; Verino's repo stays small and permissive |
| T-002 | 2026-11 | design | Engines are reused behind an adapter: Renode, Espressif QEMU, LabWired are candidates; S0 picks | a CPU core plus peripherals is years of work that already exists |
| T-003 | 2026-11 | design | Engines run as separate processes, spoken to over their own protocol (monitor, socket, gdb) | keeps a GPL engine (QEMU) out of Simora's own code |
| T-004 | 2026-11 | design | Device models are register files with behaviour hooks, described in YAML and written in C++ or Python; one model serves every engine through the adapter | models are the product's lasting value; they must not be tied to one engine |
| T-005 | 2026-11 | design | Open core (permissive licence, Apache-2.0 planned) + paid hosted service → changed by T-015 | builds a model community and lets Verino use it; matches how the market pays (PROJECT.md section 8) |
| T-006 | 2026-11 | design | AI agents first: every command has a JSON output, failures say what to change, an MCP server wraps the CLI | the product is used by agents as much as by people |
| T-007 | 2026-11 | design | Name chosen: Simora (2026-11-27, was Tezgah); trademarks and domains are checked before publishing | "simulator for AI agents" names are crowded (PROJECT.md section 7) |
| T-008 | 2026-11 | design | Hardware test rig (HIL) stays in Verino for now; Simora only reads its results for model parity | the rig needs boards and wiring; the sim does not |
| T-009 | 2026-11 | design | ESP32 runs on Espressif QEMU with Simora's patch (I2C bridge, run control) | S0: the only engine tried that boots unmodified ESP-IDF 6.1 (docs/history/s0-findings.md) |
| T-010 | 2026-11 | design | STM32 runs on Renode for now; LabWired is the second choice | S0: both run Verino's STM32 build; Renode ran it ~11x faster (6x counting start-up) |
| T-011 | 2026-11 | design | LabWired is treated as rival and as a source: S1 tries to read its MIT device files | it has 131 device models; writing them again is waste |
| T-012 | 2026-11 | design | ESP32 networking is simulated through QEMU's Ethernet (open_eth), not Wi-Fi; Verino hides the bring-up behind one call | QEMU has no Wi-Fi radio; everything above esp_netif is the same code (docs/network.md) |
| T-013 | 2026-11-29 | S3 | Professionals first; first MCUs ESP32, ESP32-C3, BlackPill F411; the simulation runs on the server, the browser only draws | owner's choice; native engines are faster than browser builds |
| T-014 | 2026-12-03 | S3 | Not published for now; accounts, plans and launch (S3-06, S3-07) deferred | owner's choice |
| T-015 | 2026-12-22 | restructure | Proprietary, all rights reserved (LICENSE); no open-source licence; third-party parts in NOTICE.md | the repository is public only for a while; an open licence given once cannot be taken back, this can still be opened later |
| T-016 | 2026-11-30 | S3-04c | Models enforce datasheet timing by default; `lenient: true` turns it off per board | a driver that passes must not rely on what the simulation forgives |
| T-017 | 2026-12-02 | S3-05 | The workbench assistant defaults to Haiku 5.5 | passes every evaluation task at the lowest cost (docs/pricing-inputs.md) |
| T-018 | 2026-12-22 | restructure | Repository layout as in the owner's other projects: CLAUDE.md rules, STATUS, DECISIONS, one step file per step, history not read | few tokens per session; any session can continue |
| T-019 | 2026-12-22 | restructure | CI runs `scripts/check.sh` on push; the scenario job starts by hand only and needs the secret CROSS_REPO_TOKEN | scenarios need the private Verino repositories; a nightly run would spend paid minutes once the repository is private |
| T-020 | 2026-12-22 | owner | No OpenRouter credit is spent from development sessions, whatever key the environment offers; model evaluations run on the session's own Claude models as subagents (`simora subeval`) | owner's choice |
| T-021 | 2026-12-22 | 02 | The full scenario run happens in GitHub Actions, started by hand, in 8 parts on ubuntu-24.04; only result lines are logged | free minutes while the repository is public; hours in one container; Verino's code must not show in public logs |
| T-022 | 2026-12-22 | owner | Phase 6 is MCU and driver range (drivers on every family, ESP32-C6, nRF52840, STM32G4/C0), product work becomes phase 7; RP2040 waits | Renode has no RP2040 and the community models are frozen; ESP32-C6 builds with Verino today |
| T-023 | 2026-12-23 | 6/02, owner | The ESP32-C6 runs on Espressif's esp-emulator (closed program, own process, installed from Espressif's releases, never shipped by Simora); QEMU stays for the ESP32, S3 and C3 | it runs Simora's models unchanged with exact, repeatable time; QEMU does not reach the app on the C6. The adapter keeps the engine replaceable |
| T-024 | 2026-12-23 | 6/05a | On the nRF52840 Verino uses the units with DMA (TWIM, SPIM, UARTE), and Simora models what Renode lacks for them, instead of the old TWI, SPI and UART units that Renode has | Nordic calls the old units deprecated and leaves them out of newer chips; firmware must not be shaped by what the simulator happens to have |
| T-025 | 2026-12-23 | session, owner has no board | Phase 8: Simora checks the chip's setup (pins, clocks) before a bus reaches a part, by default as in T-016; `lenient: true` turns it off | without a board, the most useful step is to fail what a real chip would fail; the RT1064 backend passed everything with no pad set up |
| T-026 | 2026-12-24 | owner | Phase 9 is the first use of the workbench: result within seconds, in view, with a next thing to try; more chips and model gaps come after it | chips and drivers are broad now, and the first minutes decide whether a customer stays |
| T-027 | 2026-12-24 | session, owner: "decide yourself" | Phase 10: every pin and every kind of part works on every board of the workbench, or the workbench says why not; docs/pins.md and docs/parts.md are generated by checks | one board tried by hand hides what the other 21 do |
| T-028 | 2026-12-24 | session, owner: "decide yourself" | Phases 11 and 12: the same for every feature of Verino (docs/features.md); a gap is closed in Verino or in the engine, or refused in words | a customer picks the board first and meets the gap last |
| T-029 | 2026-12-24 | session | No `vr::sleep` on the i.MX RT1064 until a board is there | STOP switches off the flash and clocks it runs from; a model cannot prove the way back |
| T-030 | 2026-12-24 | session, owner: "decide yourself" | Phase 13: STM32H743 (Nucleo-H743ZI) in Verino's stand-alone mode and in Simora, on Renode's platform with Simora's own RCC, PWR, SPI and ADC | the fastest common STM32 line; Renode has the core, so the work is in the units |
| T-031 | 2026-12-24 | session, owner: "decide yourself" | Phase 14: Verino carries one FreeRTOS kernel (V10.3.1, MIT, as in ST's Cube) for every board whose SDK has none; it joins a build only when the project includes verino_rtos.h | 14 of 22 boards had no RTOS; one version behaves the same everywhere |
| T-032 | 2026-12-24 | session, owner: "decide yourself" | Phase 15: measure and shorten the wait between "Run" and the first serial output in the workbench | with every feature on every board, the first build is what a newcomer meets first |
| T-033 | 2026-12-24 | session, owner: "decide yourself" | Phase 16: parts that fail (unplugged, noisy, power cut) in scenarios, in the workbench and against every Verino driver | error paths are what a bench test rarely reaches and a simulator reaches every time |
| T-034 | 2026-12-24 | session, owner: "decide yourself" | Phase 17: `simora stress` compares an app with its own normal work while parts fail; examples and the assistant report a missing part and go on, no `fatal` for a part | nobody writes a scenario for each failure, and an app that stops for good at a loose cable is what a beginner copies |
