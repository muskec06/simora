# Phase 24 — Updates and flash life

## Handoff notes

### phase-24/01 — done (d540c6f)
- simora/flashwear.py (`FlashWear.poll/summary/note`): sector erases from renode.log and qemu.log; life = data sheet cycles x time between erases. Report `flash_wear`,
  scenario key `flash_years` (fails the run), hint, workbench note, JUnit case. Simora's flash units log each erase; FlashTell.cs for Renode's F4 and H7 units.
- spikes/flash-wear on 12 boards: expected life from the layout of Verino's store and of NVS; the twin asks for more.
- Found: `vr::Settings` (STM32, nRF52, RT1064) erased every area twice in a round. Fixed in Verino: twice the life, half the pause.
- Next step will use: `power` steps and services http with Verino's examples/ota. Run: `bash scripts/scenarios.sh flash-wear`
